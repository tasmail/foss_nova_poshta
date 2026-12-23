import frappe
import pytest

from foss_nova_poshta import jobs
from foss_nova_poshta import shipment as np_shipment
from foss_nova_poshta.setup import install
from foss_nova_poshta.setup.fields import custom_fields
from tests.fakes import FAKE_KEY, FIXTURES, fixture
from tests.integration import world
from tests.integration.conftest import directory_answers, enable, make_account, make_user, use_transport

PDF = (FIXTURES.parent / "blank.pdf").read_bytes()


@pytest.fixture
def ready():
	enable()
	make_account()
	use_transport()
	jobs.sync_directories()
	account = frappe.get_doc("Nova Poshta Account", world.COMPANY)
	account.update(
		{
			"sender_ref": "00000000-0000-4000-8000-000000000301",
			"contact_ref": "00000000-0000-4000-8000-000000000311",
			"sender_phone": "380000000001",
			"sender_city": world.CITY_A,
			"sender_branch": world.BRANCH_A,
		}
	)
	account.save()
	answers = directory_answers()
	answers["InternetDocument.save"] = fixture("internetdocument_save")
	answers["InternetDocument.delete"] = fixture("internetdocument_delete")
	transport = use_transport(answers)
	pdfs = []

	def pdf(url, timeout):
		pdfs.append(url)
		return PDF

	frappe.flags.np_pdf_transport = pdf
	yield transport, pdfs
	frappe.flags.pop("np_pdf_transport", None)


def test_the_custom_fields_exist_and_go_with_uninstall():
	for doctype, fields in custom_fields().items():
		for field in fields:
			assert frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]})
	install.before_uninstall()
	assert not frappe.db.exists("Custom Field", {"dt": "Shipment", "fieldname": "np_city"})
	install.sync_fields()
	assert frappe.db.exists("Custom Field", {"dt": "Shipment", "fieldname": "np_city"})


def test_the_fields_go_from_quotation_to_order_to_shipment_and_results_do_not(ready):
	from erpnext.selling.doctype.quotation.quotation import make_sales_order

	world.build()
	quotation = frappe.get_doc(
		{
			"doctype": "Quotation",
			"quotation_to": "Customer",
			"party_name": world.CUSTOMER,
			"company": world.COMPANY,
			"currency": "UAH",
			"selling_price_list": world.PRICE_LIST,
			"shipping_rule": world.RULE,
			"items": [{"item_code": world.ITEM, "qty": 1, "rate": 500}],
			**world.ORDER_FIELDS,
		}
	).insert(ignore_permissions=True)
	quotation.submit()
	order = make_sales_order(quotation.name)
	assert order.np_city == world.CITY_B and order.np_branch == world.BRANCH_B
	assert order.np_recipient_name == "Вигаданенко Петро"

	submitted = world.sales_order()
	frappe.db.set_value("Sales Order", submitted.name, "np_waybill_number", "20400000000009")
	copy = frappe.copy_doc(frappe.get_doc("Sales Order", submitted.name), ignore_no_copy=False)
	assert not copy.np_waybill_number and copy.np_city == world.CITY_B

	ship = world.shipment(world.delivery_note(submitted))
	assert ship.service_provider == "Nova Poshta" and ship.np_branch == world.BRANCH_B
	assert ship.np_cod_amount == 1000 and ship.pickup_from and ship.description_of_content
	assert not ship.awb_number


def test_create_print_lock_and_delete_a_waybill(ready):
	transport, pdfs = ready
	order = world.sales_order()
	note = world.delivery_note(order)
	ship = world.shipment(note)
	answer = np_shipment.create_waybill(ship.name)
	assert answer == {"number": "20400000000001"} and FAKE_KEY not in frappe.as_json(answer)
	(request,) = transport.calls("InternetDocument.save")
	assert (
		request["RecipientAddressName"] == "2"
		and request["BackwardDeliveryData"][0]["RedeliveryString"] == "1000"
	)
	ship.reload()
	assert (ship.awb_number, ship.shipment_id, ship.status, ship.tracking_status) == (
		"20400000000001",
		"00000000-0000-4000-8000-000000000401",
		"Booked",
		"In Progress",
	)
	assert ship.shipment_amount == 95 and "20400000000001" in ship.tracking_url
	assert frappe.db.get_value("Delivery Note", note.name, "np_waybill_number") == "20400000000001"
	assert frappe.db.get_value("Sales Order", order.name, "np_waybill_number") == "20400000000001"
	files = frappe.get_all(
		"File", filters={"attached_to_name": ship.name}, fields=["file_name", "is_private", "file_url"]
	)
	assert [(f.file_name, f.is_private) for f in files] == [("np-waybill-20400000000001.pdf", 1)]
	assert FAKE_KEY not in files[0].file_url and pdfs[0].endswith(FAKE_KEY)

	sticker = np_shipment.print_document(ship.name, "sticker")
	assert sticker.startswith("/private/files/") and FAKE_KEY not in sticker
	assert "printMarking100x100" in pdfs[-1]

	ship.np_branch = world.BRANCH_A
	with pytest.raises(frappe.ValidationError, match="delete the waybill first"):
		ship.save()
	ship.reload()
	with pytest.raises(frappe.ValidationError, match="before you cancel"):
		ship.cancel()

	np_shipment.delete_waybill(ship.name)
	assert transport.calls("InternetDocument.delete") == [
		{"DocumentRefs": ["00000000-0000-4000-8000-000000000401"]}
	]
	ship.reload()
	assert not ship.awb_number and ship.status == "Submitted" and not ship.tracking_status
	assert not frappe.db.get_value("Delivery Note", note.name, "np_waybill_number")
	assert not frappe.get_all("File", filters={"attached_to_name": ship.name})


def test_a_carrier_error_keeps_the_shipment_as_it_was(ready):
	transport, _ = ready
	transport.answers["InternetDocument.save"] = fixture("error_branch_not_found")
	ship = world.shipment(world.delivery_note(world.sales_order()))
	with pytest.raises(frappe.ValidationError, match="recipient's Nova Poshta branch was not found"):
		np_shipment.create_waybill(ship.name)
	assert not frappe.db.get_value("Shipment", ship.name, "awb_number")


def test_a_latin_recipient_name_is_refused(ready):
	ship = world.shipment(world.delivery_note(world.sales_order(np_recipient_name="Petro Vygadanenko")))
	with pytest.raises(frappe.ValidationError, match="Ukrainian letters"):
		np_shipment.create_waybill(ship.name)


def test_notes_of_different_recipients_are_refused(ready):
	first = world.delivery_note(world.sales_order())
	second = world.delivery_note(world.sales_order(np_recipient_name="Казковий Іван"))
	with pytest.raises(frappe.ValidationError, match="different Nova Poshta recipients"):
		world.shipment(first, second)


def test_the_advance_is_subtracted_once_per_order(ready):
	order = world.sales_order(rate=500, items_qty=2)
	frappe.db.set_value("Sales Order", order.name, "advance_paid", 300)
	first, second = world.delivery_note(order, qty=1), world.delivery_note(order, qty=1)
	ship = world.shipment(first, second, submit=False)
	assert ship.np_cod_amount == 700


def test_payment_control_collects_the_amount(ready):
	transport, _ = ready
	ship = world.shipment(world.delivery_note(world.sales_order(np_cod=0, np_payment_control=1)))
	assert ship.np_cod_amount == 1000
	np_shipment.create_waybill(ship.name)
	(request,) = transport.calls("InternetDocument.save")
	assert request["AfterpaymentOnGoodsCost"] == "1000" and "BackwardDeliveryData" not in request


def test_the_form_prefill_gives_the_values_to_allowed_users_only(ready):
	from erpnext.stock.doctype.delivery_note.delivery_note import make_shipment

	draft = make_shipment(world.delivery_note(world.sales_order()).name)
	values = np_shipment.prefill(frappe.as_json(draft.as_dict()))
	assert values["service_provider"] == "Nova Poshta" and values["np_branch"] == world.BRANCH_B
	assert values["np_cod_amount"] == 1000
	frappe.set_user(make_user("np-sales-user@example.com", ["Sales User"]))
	with pytest.raises(frappe.PermissionError):
		np_shipment.prefill(frappe.as_json(draft.as_dict()))


def test_a_sales_user_sees_the_switch_but_not_the_settings():
	from frappe.client import get_single_value

	from foss_nova_poshta import frappe_glue

	enable()
	frappe.set_user(make_user("np-sales-user@example.com", ["Sales User"]))
	assert frappe_glue.is_enabled in frappe.whitelisted and frappe_glue.is_enabled() is True
	with pytest.raises(frappe.PermissionError):
		get_single_value("Nova Poshta Settings", "enabled")


def test_a_user_without_the_right_is_refused(ready):
	ship = world.shipment(world.delivery_note(world.sales_order()))
	frappe.set_user(make_user("np-stock-user@example.com", ["Stock User"]))
	with pytest.raises(frappe.PermissionError):
		np_shipment.create_waybill(ship.name)
	with pytest.raises(frappe.PermissionError):
		np_shipment.print_document(ship.name, "waybill")


def test_a_sales_user_gets_the_account_order_defaults(ready):
	from foss_nova_poshta.nova_poshta.doctype.nova_poshta_account.nova_poshta_account import order_defaults

	frappe.db.set_value("Nova Poshta Account", world.COMPANY, "payment_control", 1)
	frappe.set_user(make_user("np-sales-user@example.com", ["Sales User"]))
	assert order_defaults("Sales Order", world.COMPANY) == {"payment_control": 1}
	with pytest.raises(frappe.PermissionError):
		order_defaults("Nova Poshta Account", world.COMPANY)


def _invoice(source):
	"""A submitted Sales Invoice made by the standard mapper from a delivery note or a sales order."""
	if source.doctype == "Delivery Note":
		from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_invoice
	else:
		from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice
	doc = make_sales_invoice(source.name)
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc


def test_the_shortcut_finds_the_delivery_note_and_its_shipment(ready):
	order = world.sales_order()
	assert np_shipment.waybill_target("Sales Order", order.name) == {"notes": []}
	note = world.delivery_note(order)
	invoice = _invoice(note)
	for doctype, name in (
		("Sales Order", order.name),
		("Delivery Note", note.name),
		("Sales Invoice", invoice.name),
	):
		assert np_shipment.waybill_target(doctype, name) == {"delivery_note": note.name}

	ship = world.shipment(note)
	assert ship.service_provider == "Nova Poshta" and ship.np_branch == world.BRANCH_B
	assert np_shipment.waybill_target("Sales Invoice", invoice.name) == {"shipment": ship.name}
	np_shipment.create_waybill(ship.name)
	assert frappe.db.get_value("Sales Invoice", invoice.name, "np_waybill_number") == "20400000000001"
	(state,) = np_shipment.payment_state(ship.name)
	assert state.name == invoice.name and state.outstanding_amount == 1000
	np_shipment.delete_waybill(ship.name)
	assert not frappe.db.get_value("Sales Invoice", invoice.name, "np_waybill_number")

	second = world.delivery_note(world.sales_order())
	frappe.db.set_value("Delivery Note Item", {"parent": second.name}, "against_sales_order", order.name)
	assert np_shipment.waybill_target("Sales Order", order.name) == {
		"notes": sorted([note.name, second.name])
	}
	with pytest.raises(frappe.ValidationError, match="Unknown document"):
		np_shipment.waybill_target("Quotation", order.name)


def test_an_invoice_of_the_order_finds_its_notes_and_gets_the_waybill(ready):
	order = world.sales_order()
	invoice = _invoice(order)
	note = world.delivery_note(order)
	assert np_shipment.waybill_target("Sales Invoice", invoice.name) == {"delivery_note": note.name}
	ship = world.shipment(note)
	np_shipment.create_waybill(ship.name)
	assert frappe.db.get_value("Sales Invoice", invoice.name, "np_waybill_number") == "20400000000001"
	assert [row.name for row in np_shipment.payment_state(ship.name)] == [invoice.name]


def test_returns_are_not_delivery_notes_or_invoices_of_the_waybill(ready):
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return as return_invoice
	from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_return as return_note

	order = world.sales_order()
	note = world.delivery_note(order)
	invoice = _invoice(note)
	for make, source in ((return_note, note), (return_invoice, invoice)):
		doc = make(source.name)
		doc.insert(ignore_permissions=True)
		doc.submit()
		if doc.doctype == "Sales Invoice":
			credit = doc.name
	assert np_shipment.waybill_target("Sales Order", order.name) == {"delivery_note": note.name}
	ship = world.shipment(note)
	np_shipment.create_waybill(ship.name)
	assert not frappe.db.get_value("Sales Invoice", credit, "np_waybill_number")
	assert [row.name for row in np_shipment.payment_state(ship.name)] == [invoice.name]


def test_an_older_shipment_does_not_overwrite_the_order_invoice(ready):
	from foss_nova_poshta import tracking as np_tracking

	order = world.sales_order(rate=500, items_qty=2)
	invoice = _invoice(order)
	older = world.shipment(world.delivery_note(order, qty=1))
	newer = world.shipment(world.delivery_note(order, qty=1))
	np_shipment.create_waybill(newer.name)
	assert frappe.db.get_value("Sales Invoice", invoice.name, "np_waybill_number") == "20400000000001"
	np_tracking.apply(frappe.get_doc("Shipment", older.name), {"code": "5", "text": "Older"})
	np_tracking.apply(frappe.get_doc("Shipment", newer.name), {"code": "5", "text": "Newer"})
	np_tracking.apply(frappe.get_doc("Shipment", older.name), {"code": "5", "text": "Older"})
	assert frappe.db.get_value("Sales Invoice", invoice.name, "np_status") == "Newer"
