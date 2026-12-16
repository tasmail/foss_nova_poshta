"""Desk actions beyond the waybill: the registry, the price estimate and the return order."""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from foss_nova_poshta import frappe_glue
from foss_nova_poshta.np_api import services, waybill
from foss_nova_poshta.np_api.client import NovaPoshtaError
from foss_nova_poshta.shipment import NP, _load, _uah_rate

# Stored, not shown through a translation: the same language as the carrier's return status that replaces it.
RETURN_REQUESTED = "Повернення замовлено"


@frappe.whitelist()
def add_to_registry(shipments):
	"""The list action "Add to Nova Poshta registry": booked shipments of one company, not yet in a registry."""
	frappe_glue.require_enabled()
	docs = []
	for name in frappe.parse_json(shipments) or []:
		doc = frappe.get_doc("Shipment", name)
		frappe.has_permission("Shipment", "write", doc, throw=True)
		if doc.docstatus != 1 or doc.service_provider != NP or doc.status != "Booked" or not doc.shipment_id:
			frappe.throw(_("Shipment {0} has no open Nova Poshta waybill.").format(name))
		if doc.np_registry_number:
			frappe.throw(_("Shipment {0} is already in registry {1}.").format(name, doc.np_registry_number))
		docs.append(doc)
	if not docs:
		frappe.throw(_("Select the shipments first."))
	if len({d.pickup_company for d in docs}) > 1:
		frappe.throw(_("Select the shipments of one company."))
	client = frappe_glue.client_for(frappe_glue.account_for_company(docs[0].pickup_company))
	try:
		registry = services.add_to_registry(
			client, [d.shipment_id for d in docs], frappe.utils.getdate(nowdate()).strftime("%d.%m.%Y")
		)
	except NovaPoshtaError as error:
		frappe_glue.throw(error)
	for doc in docs:
		if doc.shipment_id in registry["added"]:
			doc.db_set({"np_registry_number": registry["number"], "np_registry_ref": registry["ref"]})
	return {"number": registry["number"], "added": len(registry["added"]), "errors": registry["errors"]}


@frappe.whitelist()
def print_registry(shipment):
	"""The carrier's registry PDF, fetched on the server and attached to this shipment as a private file."""
	doc = _load(shipment, "read")
	if not doc.np_registry_ref:
		frappe.throw(_("This shipment is not in a registry."))
	client = frappe_glue.client_for(frappe_glue.account_for_company(doc.pickup_company))
	file_name = f"np-registry-{doc.np_registry_number}.pdf"
	existing = frappe.db.get_value(
		"File",
		{"attached_to_doctype": "Shipment", "attached_to_name": doc.name, "file_name": file_name},
		"file_url",
	)
	if existing:
		return existing
	try:
		content = client.pdf(services.registry_print_url(doc.np_registry_ref))
	except NovaPoshtaError as error:
		frappe_glue.throw(error)
	return (
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": file_name,
				"attached_to_doctype": "Shipment",
				"attached_to_name": doc.name,
				"is_private": 1,
				"content": content,
			}
		)
		.insert(ignore_permissions=True)
		.file_url
	)


@frappe.whitelist()
def estimate(doctype, name):
	"""The button "Estimate delivery" on a Sales Order or a Shipment: the carrier's cost; writes nothing."""
	if doctype not in ("Sales Order", "Shipment"):
		frappe.throw(_("Unknown document."))
	doc = frappe.get_doc(doctype, name)
	frappe.has_permission(doctype, "read", doc, throw=True)
	frappe_glue.require_enabled()
	company = doc.company if doctype == "Sales Order" else doc.pickup_company
	account = frappe_glue.account_for_company(company)
	# Amounts below are in the company currency, as on the waybill; the carrier takes UAH.
	rate = _uah_rate(frappe._dict(pickup_company=company))
	if doctype == "Sales Order":
		weight = flt(doc.total_net_weight) or flt(account.box_weight)
		seats, cost = 1, flt(doc.base_grand_total)
		advance = flt(doc.advance_paid) * flt(doc.conversion_rate or 1)
		cod = waybill.cod_amount([(cost, doc.name)], {doc.name: advance}) if doc.np_cod else 0
	else:
		weight = flt(doc.total_weight)
		seats = sum(max(int(p.count or 1), 1) for p in doc.shipment_parcel) or 1
		cost = flt(doc.value_of_goods)
		cod = flt(doc.np_cod_amount) if doc.np_cod else 0
	cost, cod = cost * rate, cod * rate
	try:
		return services.estimate(
			frappe_glue.client_for(account),
			city_sender=account.sender_city,
			city_recipient=doc.np_city,
			weight=weight,
			seats=seats,
			cost=cost,
			service_type=waybill.service_type(account.sender_pickup, doc.np_service_type),
			cargo_type=account.cargo_type,
			cod_amount=cod,
		)
	except NovaPoshtaError as error:
		frappe_glue.throw(error)


@frappe.whitelist()
def create_return(shipment):
	"""The button "Create return waybill" on a delivered shipment: the carrier's return order to the sender."""
	doc = _load(shipment, "write")
	if doc.tracking_status != "Delivered" or not doc.awb_number:
		frappe.throw(_("A return can be made only for a delivered parcel."))
	if doc.np_return_number:
		frappe.throw(_("A return already exists: {0}.").format(doc.np_return_number))
	client = frappe_glue.client_for(frappe_glue.account_for_company(doc.pickup_company))
	try:
		order = services.create_return(client, doc.awb_number)
	except NovaPoshtaError as error:
		frappe_glue.throw(error)
	doc.db_set(
		{"np_return_number": order["number"], "np_return_status": RETURN_REQUESTED, "np_return_code": ""}
	)
	return {"number": order["number"]}
