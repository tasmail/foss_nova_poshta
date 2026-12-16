import frappe
from frappe import _
from frappe.model.document import Document

from foss_nova_poshta import frappe_glue


class NovaPoshtaSettings(Document):
	pass


@frappe.whitelist()
def update_directories():
	"""The button "Update directories now": the daily job, queued at once."""
	frappe.has_permission("Nova Poshta Settings", "write", throw=True)
	frappe_glue.require_enabled()
	if not frappe_glue.any_enabled_account():
		frappe.throw(_("Add an enabled Nova Poshta Account with its API key first."))
	frappe.enqueue(
		"foss_nova_poshta.jobs.sync_directories",
		queue="long",
		timeout=3600,
		job_id="foss_nova_poshta_sync_directories",
		deduplicate=True,
	)
	return _("The directories are being updated. This can take several minutes.")
