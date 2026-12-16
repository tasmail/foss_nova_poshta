"""The Nova Poshta block of the Webshop cart, plugged into the Shop Delivery app (`foss_shop_delivery`) with its
`shop_delivery_carriers` hook: that app loads the script, opens the block and holds the order while it is incomplete.
Every method is for signed-in users only (no `allow_guest`): Frappe answers a guest with 403. The one write takes no
document name: it acts on the session user's own cart, only on its Nova Poshta fields."""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import flt, fmt_money

from foss_nova_poshta import frappe_glue
from foss_nova_poshta.np_api import cart, services, waybill
from foss_nova_poshta.np_api.client import NovaPoshtaError
from foss_nova_poshta.np_api.directories import PARCEL_LOCKER
from foss_nova_poshta.shipment import is_np_rule


def shop_installed():
	return "webshop" in frappe.get_installed_apps()


def applies(rule):
	"""The Shop Delivery hook: a rule ticked "Nova Poshta delivery" opens the block while Nova Poshta is switched on."""
	return frappe_glue.enabled() and is_np_rule(rule)


def is_complete(quotation):
	"""The Shop Delivery hook: the cart's block allows the order (a city and a branch, or the door address)."""
	return cart.is_complete({field: quotation.get(field) for field in cart.WRITABLE})


def _cart():
	if not shop_installed():
		frappe.throw(_("The online shop is not installed."))
	from webshop.webshop.shopping_cart.cart import _get_cart_quotation

	return _get_cart_quotation()


def _state(quotation):
	values = {field: quotation.get(field) or "" for field in cart.WRITABLE}
	# A new block starts with the recipient of the cart's contact; it is saved with the block.
	person = quotation.contact_person or frappe.db.get_value(
		"Contact", {"email_id": quotation.contact_email or frappe.session.user}
	)
	if not values["np_recipient_name"] and person:
		contact = frappe.db.get_value(
			"Contact",
			person,
			["first_name", "last_name", "mobile_no", "phone"],
			as_dict=True,
		)
		if contact:
			values["np_recipient_name"] = " ".join(filter(None, [contact.last_name, contact.first_name]))
			values["np_recipient_phone"] = (
				values["np_recipient_phone"] or contact.mobile_no or contact.phone or ""
			)
	values["np_rule"] = is_np_rule(quotation.shipping_rule)
	values["city_label"] = frappe.db.get_value("Nova Poshta City", values["np_city"], "city_name") or ""
	values["branch_label"] = (
		frappe.db.get_value("Nova Poshta Branch", values["np_branch"], "description") or ""
	)
	values["complete"] = cart.is_complete(values)
	return values


@frappe.whitelist(methods=["GET"])
@rate_limit(limit=120, seconds=60)
def search_cities(txt=""):
	text = cart.query_text(txt)
	if not text or not frappe_glue.enabled():
		return []
	rows = frappe.get_all(
		"Nova Poshta City",
		filters={"city_name": ["like", f"{text}%"]},
		fields=["name", "city_name", "area"],
		order_by="city_name asc",
		limit_page_length=cart.MAX_ROWS,
		ignore_permissions=True,
	)
	return [{"value": r.name, "label": f"{r.city_name} ({r.area})" if r.area else r.city_name} for r in rows]


@frappe.whitelist(methods=["GET"])
@rate_limit(limit=120, seconds=60)
def search_branches(city, service_type, txt=""):
	if not city or not frappe_glue.enabled():
		return []
	filters = {"city": city, "disabled": 0}
	filters["branch_type"] = PARCEL_LOCKER if service_type == waybill.TO_LOCKER else ["!=", PARCEL_LOCKER]
	text = (txt or "").strip()
	or_filters = {"number": ["like", f"{text}%"], "description": ["like", f"%{text}%"]} if text else None
	rows = frappe.get_all(
		"Nova Poshta Branch",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "description"],
		order_by="number asc",
		limit_page_length=cart.MAX_ROWS,
		ignore_permissions=True,
	)
	return [{"value": r.name, "label": r.description} for r in rows]


@frappe.whitelist(methods=["GET"])
def get_delivery():
	"""The block of the session user's cart."""
	if not frappe_glue.enabled():
		return {"np_rule": False}
	return {**_state(_cart()), "messages": {text: _(text) for text in cart.CART_TEXTS}}


@frappe.whitelist(methods=["POST"])
def save_delivery(values):
	"""The one write: only the delivery fields of the session user's own draft cart, after the checks."""
	frappe_glue.require_enabled()
	quotation = _cart()
	if quotation.docstatus != 0 or not is_np_rule(quotation.shipping_rule):
		frappe.throw(_("Choose Nova Poshta delivery in the cart first."))
	clean = cart.clean_values(frappe.parse_json(values) or {})
	branch = None
	if clean["np_branch"]:
		branch = frappe.db.get_value(
			"Nova Poshta Branch", clean["np_branch"], ["branch_type", "city", "disabled"], as_dict=True
		)
	if not frappe.db.exists("Nova Poshta City", clean["np_city"]):
		frappe.throw(_("Choose the recipient's city."))
	try:
		cart.check_values(clean, branch)
	except NovaPoshtaError as error:
		frappe_glue.throw(error)
	if clean["np_service_type"] == waybill.TO_DOOR:
		clean["np_branch"] = ""
	else:
		clean.update({"np_street": "", "np_house": "", "np_flat": ""})
	from webshop.webshop.shopping_cart.cart import system_permissions

	quotation.update(clean)
	quotation.flags.ignore_permissions = True
	with system_permissions():
		quotation.save()
	return _state(quotation)


ESTIMATES_PER_MINUTE = 20


def _limit_estimates():
	"""At most `ESTIMATES_PER_MINUTE` carrier estimates a minute per signed-in user."""
	key = frappe.cache.make_key(f"foss_nova_poshta:estimates:{frappe.session.user}")
	count = frappe.cache.incr(key)
	if count == 1:
		frappe.cache.expire(key, 60)
	if count > ESTIMATES_PER_MINUTE:
		frappe.throw(_("Too many requests. Try again in a minute."), frappe.TooManyRequestsError)


@frappe.whitelist(methods=["GET"])
def estimate():
	"""The carrier's cost for the cart, as information (the price the buyer pays is the Shipping Rule's)."""
	if not frappe_glue.enabled():
		return None
	_limit_estimates()
	quotation = _cart()
	if not (is_np_rule(quotation.shipping_rule) and quotation.np_city and quotation.np_service_type):
		return None
	account = frappe.db.get_value("Nova Poshta Account", {"company": quotation.company, "enabled": 1})
	if not account:
		return None
	account = frappe.get_doc("Nova Poshta Account", account)
	weight = flt(quotation.total_net_weight) or flt(account.box_weight)
	service_type = waybill.service_type(account.sender_pickup, quotation.np_service_type)
	amount = flt(quotation.grand_total)
	key = cart.estimate_cache_key(account.sender_city, quotation.np_city, weight, service_type, amount)
	cached = frappe.cache.get_value(key)
	if cached:
		return with_cost_text(cached)
	try:
		result = services.estimate(
			frappe_glue.client_for(account),
			city_sender=account.sender_city,
			city_recipient=quotation.np_city,
			weight=weight,
			seats=1,
			cost=amount,
			service_type=service_type,
			cargo_type=account.cargo_type,
			cod_amount=amount,
		)
	except NovaPoshtaError:
		return None
	frappe.cache.set_value(key, result, expires_in_sec=600)
	return with_cost_text(result)


def with_cost_text(result):
	"""The estimate with its cost formatted by the site's number format: a website page has no Desk helpers
	(`format_number` needs the Desk boot data), so the cart shows this text as it is."""
	return {**result, "cost_text": fmt_money(result["cost"], precision=2)}
