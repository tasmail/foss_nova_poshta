"""Custom fields on install and migrate, removed on uninstall."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from foss_nova_poshta.setup.fields import custom_fields


def after_install():
	sync_fields()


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
	frappe.clear_cache()
