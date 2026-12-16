"""Scheduled jobs. Each one does nothing while Nova Poshta Settings is switched off."""

import frappe
from frappe.utils import now_datetime

from foss_nova_poshta import frappe_glue
from foss_nova_poshta.np_api import directories


def sync_directories():
	"""Daily: cities, then branches (with parcel lockers when chosen); a branch gone from the answer is disabled."""
	if not frappe_glue.enabled():
		return
	account = frappe_glue.any_enabled_account()
	if not account:
		return
	client = frappe_glue.client_for(account)
	include_lockers = bool(frappe.db.get_single_value("Nova Poshta Settings", "include_parcel_lockers"))

	city_rows = list(directories.city_rows(client))
	if not city_rows:
		return  # an empty answer is not a country without cities: keep what is stored
	_write("Nova Poshta City", directories.CITY_FIELDS, city_rows)
	cities = set(frappe.get_all("Nova Poshta City", pluck="name"))
	branches = [row for row in directories.branch_rows(client, include_lockers) if row["city"] in cities]
	scope = directories.disable_scope(branches, include_lockers)
	_write("Nova Poshta Branch", directories.BRANCH_FIELDS, branches, disable_types=scope)

	frappe.db.set_single_value("Nova Poshta Settings", "last_directory_sync", now_datetime())
	frappe.db.commit()


def _write(doctype, fields, rows, disable_types=None):
	existing = {
		row.pop("name"): row for row in frappe.get_all(doctype, fields=["name", *fields], limit_page_length=0)
	}
	inserts, updates, missing = directories.plan_sync(
		existing, list(rows), fields, disable_missing=disable_types is not None, disable_types=disable_types
	)
	now = now_datetime()
	columns = ["name", *fields, "creation", "modified", "owner", "modified_by", "docstatus"]
	frappe.db.bulk_insert(
		doctype,
		columns,
		[
			(row["name"], *(row[f] for f in fields), now, now, "Administrator", "Administrator", 0)
			for row in inserts
		],
	)
	for name, changed in updates:
		frappe.db.set_value(doctype, name, changed, update_modified=False)
	for name in missing:
		frappe.db.set_value(doctype, name, "disabled", 1, update_modified=False)
