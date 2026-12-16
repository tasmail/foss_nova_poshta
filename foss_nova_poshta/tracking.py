"""Tracking on the Shipment: the hourly job and the "Update status" button write what `np_api.tracking` decides."""

import frappe
from frappe import _
from frappe.utils import add_days, now_datetime, nowdate

from foss_nova_poshta import frappe_glue
from foss_nova_poshta.np_api import tracking
from foss_nova_poshta.np_api.client import NovaPoshtaError
from foss_nova_poshta.shipment import NP, _load, _set_on_orders

CLEARED = {
	"shipment_id": "",
	"awb_number": "",
	"shipment_amount": 0,
	"tracking_url": "",
	"status": "Submitted",
	"tracking_status": "",
	"tracking_status_info": "",
}


def open_shipments():
	"""Submitted Nova Poshta shipments with a waybill whose parcel is not delivered or returned yet; a number the
	carrier does not find is no longer asked for three days after the pickup date."""
	rows = frappe.get_all(
		"Shipment",
		filters={
			"docstatus": 1,
			"service_provider": NP,
			"awb_number": ["is", "set"],
			"status": ["!=", "Completed"],
		},
		fields=["name", "pickup_company", "awb_number", "np_status_code", "pickup_date"],
		limit_page_length=0,
	)
	stale = add_days(nowdate(), -3)
	return [r for r in rows if not (r.np_status_code == tracking.NOT_FOUND and str(r.pickup_date) < stale)]


def apply(doc, state):
	"""Write one carrier status to a Shipment and its delivery notes and orders (all submitted: `db_set`)."""
	values = {
		"np_status_code": state["code"],
		"np_last_checked": now_datetime(),
		"tracking_status_info": state["text"],
	}
	result = tracking.outcome(state["code"])
	if result and result.get("deleted"):
		values.update(CLEARED)
		values["tracking_status_info"] = state["text"]
		doc.db_set(values, update_modified=False)
		_set_on_orders(doc, {"np_waybill_number": "", "np_status": ""})
		return
	if result:
		values.update({"tracking_status": result["tracking_status"], "status": result["status"]})
		if (
			result["tracking_status"] == tracking.RETURNED
			and state.get("return_number")
			and not doc.np_return_number
		):
			values["np_return_number"] = state["return_number"]
	doc.db_set(values, update_modified=False)
	_set_on_orders(doc, {"np_status": state["text"]})


def open_returns():
	"""Shipments whose return is under way: a return order or waybill that is not final (asked for 30 days after the
	return was requested), or a refused parcel whose return waybill number the carrier has not given yet (asked for 30
	days after the pickup date)."""
	rows = frappe.get_all(
		"Shipment",
		filters={"docstatus": 1, "service_provider": NP, "awb_number": ["is", "set"], "status": "Completed"},
		fields=[
			"name",
			"pickup_company",
			"awb_number",
			"pickup_date",
			"tracking_status",
			"np_return_number",
			"np_return_code",
			"modified",
		],
		limit_page_length=0,
	)
	recent = add_days(nowdate(), -30)
	out = []
	for r in rows:
		if r.np_return_number:
			result = tracking.outcome(r.np_return_code)
			final = r.np_return_code and result and result["final"]
			if not final and str(r.modified) >= recent:
				out.append(r)
		elif r.tracking_status == tracking.RETURNED and str(r.pickup_date) >= recent:
			out.append(r)
	return out


def _return_asks(row):
	"""Which number to ask about a return: the original waybill until the carrier names the return waybill."""
	if not row.np_return_number or not row.np_return_number.isdigit():
		return row.awb_number
	return row.np_return_number


def apply_return(doc, asked, state):
	if asked == doc.awb_number:
		if state.get("return_number"):
			doc.db_set(
				{"np_return_number": state["return_number"], "np_return_code": ""}, update_modified=False
			)
		return
	doc.db_set({"np_return_status": state["text"], "np_return_code": state["code"]}, update_modified=False)


def track_shipments():
	"""Hourly: every open shipment and every return under way, 100 numbers per call, per account."""
	if not frappe_glue.enabled():
		return
	by_company = {}
	for row in open_shipments():
		by_company.setdefault(row.pickup_company, ([], []))[0].append(row)
	for row in open_returns():
		by_company.setdefault(row.pickup_company, ([], []))[1].append(row)
	for company, (rows, returns) in by_company.items():
		name = frappe.db.get_value("Nova Poshta Account", {"company": company, "enabled": 1})
		if not name:
			continue
		account = frappe.get_doc("Nova Poshta Account", name)
		numbers = list(dict.fromkeys([r.awb_number for r in rows] + [_return_asks(r) for r in returns]))
		try:
			states = tracking.track(frappe_glue.client_for(account), numbers, account.sender_phone)
		except (NovaPoshtaError, frappe.ValidationError) as error:
			# One account without a key or with a carrier error must not stop the other companies.
			frappe.log_error(
				title="Nova Poshta tracking", message=getattr(error, "message", None) or str(error)
			)
			continue
		for row in rows:
			if row.awb_number in states:
				apply(frappe.get_doc("Shipment", row.name), states[row.awb_number])
		for row in returns:
			asked = _return_asks(row)
			if asked in states:
				apply_return(frappe.get_doc("Shipment", row.name), asked, states[asked])
		frappe.db.commit()


@frappe.whitelist()
def update_status(shipment):
	"""The button "Update status": one tracking call for this shipment."""
	doc = _load(shipment, "write")
	if not doc.awb_number:
		frappe.throw(_("This shipment has no waybill."))
	account = frappe_glue.account_for_company(doc.pickup_company)
	try:
		states = tracking.track(frappe_glue.client_for(account), [doc.awb_number], account.sender_phone)
	except NovaPoshtaError as error:
		frappe_glue.throw(error)
	if doc.awb_number in states:
		apply(doc, states[doc.awb_number])
	return {"status": doc.tracking_status_info}
