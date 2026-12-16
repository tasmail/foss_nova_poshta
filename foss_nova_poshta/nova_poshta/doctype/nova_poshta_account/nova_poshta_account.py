import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_time

from foss_nova_poshta import frappe_glue
from foss_nova_poshta.np_api.client import NovaPoshtaError
from foss_nova_poshta.np_api.directories import load_sender as load_sender_rows

SENDER_FIELDS = (
	"sender_ref",
	"sender_name",
	"contact_ref",
	"contact_name",
	"sender_phone",
	"sender_address_ref",
	"sender_address",
)


class NovaPoshtaAccount(Document):
	def validate(self):
		if self.sender_branch and self.sender_city:
			city = frappe.db.get_value("Nova Poshta Branch", self.sender_branch, "city")
			if city != self.sender_city:
				frappe.throw(_("The sender branch is not in the sender city."))
		if self.pickup_from and self.pickup_to and get_time(self.pickup_to) <= get_time(self.pickup_from):
			frappe.throw(_("Pickup to must be later than pickup from."))


@frappe.whitelist()
def load_sender(account, counterparty_ref=None):
	"""The button "Load sender from Nova Poshta": asks the carrier with the saved key and stores the sender.

	With several senders for the key, answers `{"choices": [...]}` and the form asks the user to pick one.
	"""
	doc = frappe.get_doc("Nova Poshta Account", account)
	doc.check_permission("write")
	frappe_glue.require_enabled()
	try:
		result = load_sender_rows(frappe_glue.client_for(doc), counterparty_ref or None)
	except NovaPoshtaError as error:
		frappe_glue.throw(error)
	if "choices" in result:
		return result
	doc.update({field: result[field] for field in SENDER_FIELDS})
	doc.save()
	return {"loaded": 1}


@frappe.whitelist()
def order_defaults(doctype, company):
	"""The account's defaults for a new Sales Order or Quotation, for users who may not read the account itself."""
	if doctype not in ("Sales Order", "Quotation"):
		frappe.throw(_("Not allowed."), frappe.PermissionError)
	frappe.has_permission(doctype, "create", throw=True)
	values = frappe.db.get_value(
		"Nova Poshta Account", {"company": company, "enabled": 1}, ["payment_control"]
	)
	return {"payment_control": values or 0}
