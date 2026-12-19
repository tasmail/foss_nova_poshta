"""Nova Poshta on the standard Shipment: prefill from the order, the waybill buttons and the guards."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from foss_nova_poshta import frappe_glue
from foss_nova_poshta.np_api import waybill
from foss_nova_poshta.np_api.client import NovaPoshtaError
from foss_nova_poshta.setup.fields import INPUT_FIELDNAMES

NP = "Nova Poshta"
LOCKED_FIELDS = (*INPUT_FIELDNAMES, "np_payer", "np_payment_method", "np_cod_amount")


def is_np_rule(rule):
	return bool(rule and frappe.db.get_value("Shipping Rule", rule, "np_delivery"))


def _order_of_note(delivery_note):
	return frappe.db.get_value(
		"Delivery Note Item",
		{"parent": delivery_note, "against_sales_order": ["is", "set"]},
		"against_sales_order",
	)


def _np_orders(doc):
	"""The Nova Poshta sales orders of the shipment's delivery notes, the order of the first note first."""
	orders = []
	for row in doc.get("shipment_delivery_note") or []:
		order = _order_of_note(row.delivery_note)
		if order and order not in orders:
			orders.append(order)
	return [o for o in orders if is_np_rule(frappe.db.get_value("Sales Order", o, "shipping_rule"))]


def _check_one_recipient(orders):
	values = {tuple(frappe.db.get_value("Sales Order", o, INPUT_FIELDNAMES[:-2])) for o in orders}
	if len(values) > 1:
		frappe.throw(
			_(
				"The delivery notes of this shipment go to different Nova Poshta recipients: make one shipment per recipient."
			)
		)


def fill(doc):
	"""Fill the Nova Poshta fields of a new shipment from its first sales order and the account (only empty fields)."""
	orders = _np_orders(doc)
	if not orders:
		return
	_check_one_recipient(orders)
	if doc.np_service_type:
		return
	order = frappe.db.get_value("Sales Order", orders[0], INPUT_FIELDNAMES, as_dict=True)
	doc.update(order)
	doc.service_provider = NP
	doc.carrier = NP
	account = frappe.db.get_value(
		"Nova Poshta Account",
		{"company": doc.pickup_company, "enabled": 1},
		["payer", "payment_method", "description", "pickup_from", "pickup_to"],
		as_dict=True,
	)
	if account:
		doc.np_payer = account.payer or doc.np_payer
		doc.np_payment_method = account.payment_method or doc.np_payment_method
		doc.pickup_from = account.pickup_from or doc.pickup_from
		doc.pickup_to = account.pickup_to or doc.pickup_to
		doc.description_of_content = doc.description_of_content or account.description
	doc.pickup_date = doc.pickup_date or nowdate()
	doc.description_of_content = doc.description_of_content or _("Goods")
	notes = [
		(flt(row.grand_total), _order_of_note(row.delivery_note)) for row in doc.get("shipment_delivery_note")
	]
	advances = {
		o: flt(frappe.db.get_value("Sales Order", o, "advance_paid")) for o in {n[1] for n in notes} if o
	}
	collect = doc.np_cod or doc.np_payment_control
	doc.np_cod_amount = max(waybill.cod_amount(notes, advances), 0) if collect else 0


def before_validate(doc, method=None):
	if doc.docstatus == 0:
		fill(doc)
	if doc.service_provider == NP and doc.np_cod and doc.np_payment_control:
		frappe.throw(_("Choose either cash on delivery or payment control, not both."))


@frappe.whitelist()
def prefill(doc):
	"""The form of a new shipment made from a delivery note: the values `fill` would set, before the first save."""
	doc = frappe.get_doc(frappe.parse_json(doc))
	frappe.has_permission("Shipment", "create", throw=True)
	for row in doc.get("shipment_delivery_note") or []:
		frappe.has_permission("Delivery Note", "read", row.delivery_note, throw=True)
	fill(doc)
	if doc.service_provider != NP:
		return {}
	fields = (
		*INPUT_FIELDNAMES,
		"service_provider",
		"carrier",
		"np_payer",
		"np_payment_method",
		"np_cod_amount",
		"pickup_date",
		"pickup_from",
		"pickup_to",
		"description_of_content",
	)
	return {f: doc.get(f) for f in fields}


def before_update_after_submit(doc, method=None):
	if doc.awb_number and any(doc.has_value_changed(f) for f in LOCKED_FIELDS):
		frappe.throw(
			_("This shipment has a Nova Poshta waybill: delete the waybill first to change the delivery.")
		)
	if doc.np_cod and doc.np_payment_control:
		frappe.throw(_("Choose either cash on delivery or payment control, not both."))


def before_cancel(doc, method=None):
	if doc.service_provider == NP and doc.awb_number:
		frappe.throw(_("Delete the Nova Poshta waybill before you cancel the shipment."))


def _load(shipment, right):
	doc = frappe.get_doc("Shipment", shipment)
	frappe.has_permission("Shipment", right, doc, throw=True)
	frappe_glue.require_enabled()
	if doc.docstatus != 1 or doc.service_provider != NP:
		frappe.throw(_("This is not a submitted Nova Poshta shipment."))
	return doc


def _uah_rate(doc):
	"""Amounts of the shipment are in the company currency; the carrier takes UAH."""
	currency = frappe.get_cached_value("Company", doc.pickup_company, "default_currency")
	if currency in (None, "UAH"):
		return 1.0
	from erpnext.setup.utils import get_exchange_rate

	rate = flt(get_exchange_rate(currency, "UAH", nowdate()))
	if not rate:
		frappe.throw(_("Set the exchange rate from {0} to UAH.").format(currency))
	return rate


def _payload(doc, account):
	city = frappe.db.get_value("Nova Poshta City", doc.np_city, ["city_name", "area"], as_dict=True) or {}
	branch = None
	if doc.np_branch:
		branch = frappe.db.get_value(
			"Nova Poshta Branch", doc.np_branch, ["branch_type", "city", "disabled", "number"], as_dict=True
		)
	waybill.check_branch({"service_type": doc.np_service_type, "city": doc.np_city}, branch)
	sender = {
		"city_ref": account.sender_city,
		"sender_ref": account.sender_ref,
		"contact_ref": account.contact_ref,
		"phone": account.sender_phone,
		"pickup": account.sender_pickup,
		"branch_ref": account.sender_branch,
		"address_ref": account.sender_address_ref,
	}
	recipient = {
		"service_type": doc.np_service_type,
		"city_name": city.get("city_name"),
		"area": city.get("area"),
		"branch_number": branch.number if branch else "",
		"street": doc.np_street,
		"house": doc.np_house,
		"flat": doc.np_flat,
		"name": doc.np_recipient_name,
		"phone": doc.np_recipient_phone,
	}
	date = max(getdate(doc.pickup_date or nowdate()), getdate(nowdate()))
	rate = _uah_rate(doc)
	shipment = {
		"payer": doc.np_payer,
		"payment_method": doc.np_payment_method,
		"cargo_type": account.cargo_type,
		"description": doc.description_of_content,
		"cost": flt(doc.value_of_goods) * rate,
		"date": date.strftime("%d.%m.%Y"),
		"parcels": [p.as_dict() for p in doc.shipment_parcel],
		"box": {
			"width": account.box_width,
			"length": account.box_length,
			"height": account.box_height,
			"weight": account.box_weight,
		},
		"cod": doc.np_cod,
		"payment_control": doc.np_payment_control,
		"cod_amount": flt(doc.np_cod_amount) * rate,
	}
	return waybill.build_save(sender, recipient, shipment)


def _latest_shipment(order):
	"""The newest submitted Nova Poshta shipment of a sales order (through its delivery notes)."""
	rows = frappe.db.sql(
		"""select s.name from `tabShipment` s
		join `tabShipment Delivery Note` r on r.parent = s.name and r.parenttype = 'Shipment'
		join `tabDelivery Note Item` i on i.parent = r.delivery_note
		where i.against_sales_order = %s and s.docstatus = 1 and s.service_provider = %s
		order by s.creation desc, s.name desc limit 1""",
		(order, NP),
	)
	return rows[0][0] if rows else None


def _invoices(field, values):
	"""The submitted sales invoices (not returns) with an item row whose `field` is one of `values`."""
	if not values:
		return []
	names = frappe.get_all(
		"Sales Invoice",
		filters=[["Sales Invoice Item", field, "in", values], ["docstatus", "=", 1], ["is_return", "=", 0]],
		pluck="name",
	)
	return list(dict.fromkeys(names))


def _set_on_orders(doc, values):
	"""The read-only result fields of the shipment's delivery notes and their invoices (all submitted), and of their
	sales orders and the orders' invoices when this is the order's newest shipment: an order shows its last shipment."""
	for row in doc.shipment_delivery_note:
		frappe.db.set_value("Delivery Note", row.delivery_note, values, update_modified=False)
		invoices = set(_invoices("delivery_note", [row.delivery_note]))
		order = _order_of_note(row.delivery_note)
		if order and _latest_shipment(order) == doc.name:
			frappe.db.set_value("Sales Order", order, values, update_modified=False)
			invoices.update(_invoices("sales_order", [order]))
		for invoice in invoices:
			frappe.db.set_value("Sales Invoice", invoice, values, update_modified=False)


def _submitted_notes(filters):
	names = frappe.get_list(
		"Delivery Note",
		filters=[*filters, ["docstatus", "=", 1], ["is_return", "=", 0]],
		pluck="name",
		order_by="`tabDelivery Note`.name asc",
	)
	return list(dict.fromkeys(names))


def delivery_notes(doctype, name):
	"""The submitted delivery notes of a sales document: on an invoice those of its rows, else those of its orders."""
	if doctype == "Delivery Note":
		return _submitted_notes([["name", "=", name]])
	orders = [name]
	if doctype == "Sales Invoice":
		rows = frappe.get_all(
			"Sales Invoice Item",
			filters={"parent": name, "parenttype": "Sales Invoice"},
			fields=["delivery_note", "sales_order"],
		)
		notes = [r.delivery_note for r in rows if r.delivery_note]
		if notes:
			return _submitted_notes([["name", "in", notes]])
		orders = [r.sales_order for r in rows if r.sales_order]
	if not orders:
		return []
	return _submitted_notes([["Delivery Note Item", "against_sales_order", "in", orders]])


@frappe.whitelist()
def waybill_target(doctype, name):
	"""Where "Create waybill" of a sales document goes: the shipment of its one delivery note, that note (a new
	shipment is made from it), or the list of its notes when there are several or none."""
	if doctype not in ("Sales Order", "Delivery Note", "Sales Invoice"):
		frappe.throw(_("Unknown document."))
	frappe.has_permission(doctype, "read", name, throw=True)
	notes = delivery_notes(doctype, name)
	if len(notes) != 1:
		return {"notes": notes}
	shipment = frappe.get_list(
		"Shipment",
		filters=[["Shipment Delivery Note", "delivery_note", "=", notes[0]], ["docstatus", "<", 2]],
		pluck="name",
		order_by="`tabShipment`.creation desc",
		limit=1,
	)
	return {"shipment": shipment[0]} if shipment else {"delivery_note": notes[0]}


@frappe.whitelist()
def payment_state(shipment):
	"""The invoices of the shipment's delivery notes and orders with what is still to be paid, for the form's line."""
	doc = frappe.get_doc("Shipment", shipment)
	frappe.has_permission("Shipment", "read", doc, throw=True)
	notes = [row.delivery_note for row in doc.shipment_delivery_note]
	orders = [o for o in {_order_of_note(n) for n in notes} if o]
	invoices = set(_invoices("delivery_note", notes)) | set(_invoices("sales_order", orders))
	if not invoices or not frappe.has_permission("Sales Invoice", "read"):
		return []
	return frappe.get_list(
		"Sales Invoice",
		filters={"name": ["in", sorted(invoices)]},
		fields=["name", "outstanding_amount", "currency"],
		order_by="name asc",
	)


@frappe.whitelist()
def create_waybill(shipment):
	doc = _load(shipment, "write")
	# The row lock makes a second click wait for the first one and then see its waybill: never two waybills.
	if frappe.db.get_value("Shipment", doc.name, "awb_number", for_update=True):
		frappe.throw(_("This shipment already has a waybill."))
	account = frappe_glue.account_for_company(doc.pickup_company)
	client = frappe_glue.client_for(account)
	try:
		saved = waybill.parse_saved(client.call("InternetDocument", "save", _payload(doc, account)))
	except NovaPoshtaError as error:
		frappe_glue.throw(error)
	doc.db_set(
		{
			"shipment_id": saved["ref"],
			"awb_number": saved["number"],
			"shipment_amount": saved["cost"],
			"tracking_url": waybill.tracking_url(saved["number"]),
			"status": "Booked",
			"tracking_status": "In Progress",
			"tracking_status_info": "",
			"np_status_code": "1",
		}
	)
	_set_on_orders(doc, {"np_waybill_number": saved["number"], "np_status": ""})
	# The waybill exists at the carrier now: keep it even if fetching its PDF fails below.
	frappe.db.commit()
	try:
		_attach(doc, client, "waybill")
	except NovaPoshtaError as error:
		frappe.msgprint(_(error.message), title=_("Nova Poshta"), indicator="orange")
	return {"number": saved["number"]}


@frappe.whitelist()
def delete_waybill(shipment):
	doc = _load(shipment, "write")
	if not doc.awb_number:
		frappe.throw(_("This shipment has no waybill."))
	if (doc.np_status_code or "1") != "1":
		frappe.throw(_("The parcel is already with Nova Poshta: the waybill can no longer be deleted."))
	client = frappe_glue.client_for(frappe_glue.account_for_company(doc.pickup_company))
	try:
		client.call("InternetDocument", "delete", {"DocumentRefs": [doc.shipment_id]})
	except NovaPoshtaError as error:
		frappe_glue.throw(error)
	number = doc.awb_number
	doc.db_set(
		{
			"shipment_id": "",
			"awb_number": "",
			"shipment_amount": 0,
			"tracking_url": "",
			"status": "Submitted",
			"tracking_status": "",
			"tracking_status_info": "",
			"np_status_code": "",
		}
	)
	_set_on_orders(doc, {"np_waybill_number": "", "np_status": ""})
	for name in frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": "Shipment",
			"attached_to_name": doc.name,
			"file_name": ["like", f"np-%-{number}.pdf"],
		},
		pluck="name",
	):
		frappe.delete_doc("File", name, ignore_permissions=True)


def _attach(doc, client, kind):
	file_name = f"np-{kind}-{doc.awb_number}.pdf"
	existing = frappe.db.get_value(
		"File",
		{"attached_to_doctype": "Shipment", "attached_to_name": doc.name, "file_name": file_name},
		"file_url",
	)
	if existing:
		return existing
	content = client.pdf(waybill.print_url(kind, doc.awb_number))
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"attached_to_doctype": "Shipment",
			"attached_to_name": doc.name,
			"is_private": 1,
			"content": content,
		}
	).insert(ignore_permissions=True)
	return file.file_url


@frappe.whitelist()
def print_document(shipment, kind):
	"""The carrier's waybill or sticker PDF, fetched on the server and attached as a private file; returns its URL."""
	if kind not in waybill.PRINT_URLS:
		frappe.throw(_("Unknown document."))
	doc = _load(shipment, "read")
	if not doc.awb_number:
		frappe.throw(_("This shipment has no waybill."))
	client = frappe_glue.client_for(frappe_glue.account_for_company(doc.pickup_company))
	try:
		return _attach(doc, client, kind)
	except NovaPoshtaError as error:
		frappe_glue.throw(error)
