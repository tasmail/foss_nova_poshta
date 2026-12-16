import frappe
import pytest

from foss_nova_poshta import cart as np_cart
from tests.integration import world
from tests.integration.conftest import COMPANY, make_user
from tests.integration.test_waybill import ready  # noqa: F401 - the fixture of a site ready for waybills

VALUES = {
	"np_service_type": "To branch",
	"np_city": world.CITY_B,
	"np_branch": world.BRANCH_B,
	"np_recipient_name": "Вигаданенко Петро",
	"np_recipient_phone": "380000000002",
}


def shop():
	if "webshop" not in frappe.get_installed_apps():
		pytest.skip("the shop is not installed on this site")


def buyer(email, customer):
	"""A website user whose contact links to `customer`, with a draft cart that uses the Nova Poshta rule."""
	make_user(email, [])
	frappe.db.set_value("User", email, "user_type", "Website User")
	if not frappe.db.exists("Customer", customer):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": customer,
				"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}),
				"territory": frappe.db.get_value("Territory", {"is_group": 0}) or "All Territories",
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Contact", {"email_id": email}):
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": customer,
				"email_ids": [{"email_id": email, "is_primary": 1}],
				"links": [{"link_doctype": "Customer", "link_name": customer}],
			}
		).insert(ignore_permissions=True)
	world.build()
	if not frappe.db.exists("Website Item", {"item_code": world.ITEM}):
		from webshop.webshop.doctype.website_item.website_item import make_website_item

		make_website_item(frappe.get_doc("Item", world.ITEM))
	frappe.db.delete("Quotation", {"party_name": customer, "docstatus": 0})
	quotation = frappe.get_doc(
		{
			"doctype": "Quotation",
			"quotation_to": "Customer",
			"party_name": customer,
			"company": COMPANY,
			"currency": "UAH",
			"selling_price_list": world.PRICE_LIST,
			"order_type": "Shopping Cart",
			"contact_email": email,
			"shipping_rule": world.RULE,
			"items": [{"item_code": world.ITEM, "qty": 1, "rate": 700}],
		}
	).insert(ignore_permissions=True)
	return email, quotation.name


def test_a_guest_is_refused_every_cart_method():
	frappe.set_user("Guest")
	for method in ("save_delivery", "get_delivery", "search_cities", "search_branches", "estimate"):
		with pytest.raises(frappe.PermissionError):
			frappe.is_whitelisted(getattr(np_cart, method))


def test_nova_poshta_plugs_into_the_shop_delivery_hook(ready):  # noqa: F811
	world.build()
	(entry,) = frappe.get_hooks("shop_delivery_carriers", app_name="foss_nova_poshta")
	assert entry["carrier"] == "Nova Poshta" and frappe.get_attr(entry["applies"])(world.RULE)
	if "foss_shop_delivery" in frappe.get_installed_apps():
		from foss_shop_delivery import cart as shop_cart

		assert shop_cart.carrier_for(world.RULE) == entry
	frappe.db.set_value("Nova Poshta Settings", None, "enabled", 0)
	assert not np_cart.applies(world.RULE)  # switched off: the shop shows no Nova Poshta block


def test_the_buyer_writes_only_the_delivery_of_their_own_cart(ready):  # noqa: F811
	shop()
	alice, alice_cart = buyer("np-alice@example.com", "NP Test Alice")
	bob, bob_cart = buyer("np-bob@example.com", "NP Test Bob")
	frappe.set_user(alice)
	assert np_cart.get_delivery()["np_recipient_name"] == "NP Test Alice"  # from the cart's contact
	# a website page has no app translations: they come with the block
	lang, frappe.local.lang = frappe.local.lang, "uk"
	try:
		assert np_cart.get_delivery()["messages"]["Save delivery"] == "Зберегти доставку"
	finally:
		frappe.local.lang = lang
	state = np_cart.save_delivery(frappe.as_json({**VALUES, "party_name": "NP Test Bob", "grand_total": 1}))
	assert state["complete"] and state["np_rule"] and state["branch_label"]
	frappe.set_user("Administrator")
	mine = frappe.get_doc("Quotation", alice_cart)
	assert mine.np_branch == world.BRANCH_B and mine.party_name == "NP Test Alice" and mine.grand_total == 700
	assert not frappe.db.get_value("Quotation", bob_cart, "np_branch")

	frappe.set_user(bob)
	np_cart.save_delivery(
		frappe.as_json({**VALUES, "np_service_type": "To the door", "np_street": "Уявна", "np_house": "5"})
	)
	frappe.set_user("Administrator")
	assert frappe.db.get_value("Quotation", alice_cart, "np_service_type") == "To branch"
	assert frappe.db.get_value("Quotation", bob_cart, "np_street") == "Уявна"


def test_the_cart_estimate_comes_with_its_cost_formatted_by_the_server(ready):  # noqa: F811
	"""A website page has no Desk number helpers: the cart shows the server's text of the cost."""
	shop()
	from frappe.utils import fmt_money

	from tests.fakes import fixture

	ready[0].answers["InternetDocument.getDocumentPrice"] = fixture("internetdocument_getDocumentPrice")
	alice, _alice_cart = buyer("np-alice@example.com", "NP Test Alice")
	frappe.set_user(alice)
	np_cart.save_delivery(frappe.as_json(VALUES))
	frappe.cache.delete_keys("foss_nova_poshta:estimate")
	first = np_cart.estimate()
	assert first == {"cost": 97.5, "cod_fee": 50.0, "cost_text": fmt_money(97.5, precision=2)}
	assert np_cart.estimate() == first  # the cached answer gets its text too
	frappe.set_user("Administrator")


def test_a_wrong_branch_is_refused(ready):  # noqa: F811
	shop()
	email, _ = buyer("np-alice@example.com", "NP Test Alice")
	frappe.set_user(email)
	with pytest.raises(frappe.ValidationError, match="not in the chosen city"):
		np_cart.save_delivery(frappe.as_json({**VALUES, "np_branch": world.BRANCH_A}))
	with pytest.raises(frappe.ValidationError, match="Ukrainian letters"):
		np_cart.save_delivery(frappe.as_json({**VALUES, "np_recipient_name": "Petro Vygadanenko"}))


def test_a_cart_without_a_branch_cannot_be_placed(ready):  # noqa: F811
	if "webshop" in frappe.get_installed_apps():
		_, name = buyer("np-carol@example.com", "NP Test Carol")
	else:
		world.build()
		name = (
			frappe.get_doc(
				{
					"doctype": "Quotation",
					"quotation_to": "Customer",
					"party_name": world.CUSTOMER,
					"company": COMPANY,
					"currency": "UAH",
					"selling_price_list": world.PRICE_LIST,
					"order_type": "Shopping Cart",
					"shipping_rule": world.RULE,
					"items": [{"item_code": world.ITEM, "qty": 1, "rate": 700}],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
	quotation = frappe.get_doc("Quotation", name)
	assert not np_cart.is_complete(quotation)
	if "foss_shop_delivery" in frappe.get_installed_apps():  # the gate of the Shop Delivery app asks this app
		with pytest.raises(frappe.ValidationError, match="before placing the order"):
			quotation.submit()
		quotation.reload()
	quotation.update(VALUES)
	quotation.save()
	assert np_cart.is_complete(quotation)
	quotation.submit()
	assert quotation.docstatus == 1


def test_the_city_search_needs_two_letters_and_gives_at_most_20(ready):  # noqa: F811
	frappe.set_user(make_user("np-dave@example.com", []))
	assert np_cart.search_cities("В") == []
	rows = np_cart.search_cities("Ви")
	assert rows and len(rows) <= 20 and rows[0]["value"] == world.CITY_A
	branches = np_cart.search_branches(world.CITY_A, "To parcel locker")
	assert [b["value"] for b in branches] == ["00000000-0000-4000-8000-000000000221"]
