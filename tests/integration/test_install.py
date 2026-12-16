import frappe


def test_the_doctypes_and_the_job_exist():
	for doctype in ("Nova Poshta Settings", "Nova Poshta Account", "Nova Poshta City", "Nova Poshta Branch"):
		assert frappe.db.exists("DocType", doctype)
	assert frappe.db.exists("Scheduled Job Type", {"method": "foss_nova_poshta.jobs.sync_directories"})
