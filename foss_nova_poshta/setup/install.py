"""Custom fields on install and migrate, removed on uninstall."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from foss_nova_poshta.setup.fields import EMAIL_TEMPLATES, NOTIFICATION, custom_fields, notification


def after_install():
	sync_fields()
	create_mail()


def create_mail():
	"""Created once if missing and never touched again: the site owner's switch and texts are theirs (not fixtures)."""
	for name, template in EMAIL_TEMPLATES.items():
		if not frappe.db.exists("Email Template", name):
			frappe.get_doc({"doctype": "Email Template", "name": name, **template}).insert(
				ignore_permissions=True
			)
	if not frappe.db.exists("Notification", NOTIFICATION):
		frappe.get_doc(notification()).insert(ignore_permissions=True)


def after_migrate():
	sync_fields()


def sync_fields():
	create_custom_fields(custom_fields(), update=True)


def before_uninstall():
	for doctype, fields in custom_fields().items():
		for field in fields:
			name = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]})
			if name:
				frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
	remove_dock()
	frappe.clear_cache()


def remove_dock():
	"""Drop the app's `Dock` (Frappe 16 only) and every dock row that names its module."""
	if not frappe.db.exists("DocType", "Dock"):
		return
	from frappe.desk.doctype.dock.dock import remove_sidebar_rows

	for name in frappe.get_all("Dock", filters={"app": "foss_nova_poshta"}, pluck="name"):
		frappe.delete_doc("Dock", name, ignore_permissions=True, force=True)
	remove_sidebar_rows("Nova Poshta")
