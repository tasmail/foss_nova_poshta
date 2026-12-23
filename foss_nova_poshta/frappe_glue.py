"""The thin Frappe side of the client: which account, which transport, and errors shown in plain words."""

import frappe
from frappe import _

from foss_nova_poshta.np_api.client import Client, NovaPoshtaError, http_transport

# Tests put fake transports here (`frappe.flags.np_transport`, `frappe.flags.np_pdf_transport`); production uses HTTP.
TRANSPORT_FLAG = "np_transport"
PDF_TRANSPORT_FLAG = "np_pdf_transport"


def enabled():
	return bool(frappe.db.get_single_value("Nova Poshta Settings", "enabled"))


@frappe.whitelist()
def is_enabled():
	"""Only the on/off switch for the Desk buttons: the settings themselves stay readable by their roles only."""
	return enabled()


def require_enabled():
	if not enabled():
		frappe.throw(_("Nova Poshta is switched off in Nova Poshta Settings."))


def transport():
	return frappe.flags.get(TRANSPORT_FLAG) or http_transport


def client_for(account):
	"""A client with the key of `account` (a document or a name), read on the server only."""
	if isinstance(account, str):
		account = frappe.get_doc("Nova Poshta Account", account)
	key = account.get_password("api_key", raise_exception=False)
	if not key:
		frappe.throw(_("Enter the API key in Nova Poshta Account {0}.").format(account.name))
	return Client(key, transport=transport(), pdf_transport=frappe.flags.get(PDF_TRANSPORT_FLAG))


def account_for_company(company):
	name = frappe.db.get_value("Nova Poshta Account", {"company": company, "enabled": 1})
	if not name:
		frappe.throw(_("There is no enabled Nova Poshta Account for company {0}.").format(company))
	return frappe.get_doc("Nova Poshta Account", name)


def any_enabled_account():
	name = frappe.db.get_value("Nova Poshta Account", {"enabled": 1}, order_by="creation asc")
	return frappe.get_doc("Nova Poshta Account", name) if name else None


def throw(error: NovaPoshtaError):
	"""Show a carrier error in the user's language; the text never holds the key."""
	frappe.throw(_(error.message), title=_("Nova Poshta"))
