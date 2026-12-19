import frappe


def test_the_doctypes_and_the_job_exist():
	for doctype in ("Nova Poshta Settings", "Nova Poshta Account", "Nova Poshta City", "Nova Poshta Branch"):
		assert frappe.db.exists("DocType", doctype)
	assert frappe.db.exists("Scheduled Job Type", {"method": "foss_nova_poshta.jobs.sync_directories"})


def test_the_delivery_workspace_and_report_exist():
	workspace = frappe.get_doc("Workspace", "Delivery")
	assert workspace.module == "Nova Poshta" and workspace.public == 1
	assert [s.link_to for s in workspace.shortcuts] == [
		"Shipment",
		"Delivery problems",
		"Nova Poshta Settings",
		"Sales Order",
		"Delivery Note",
		"Sales Invoice",
	]
	report = frappe.get_doc("Report", "Delivery problems")
	assert report.is_standard == "Yes" and report.ref_doctype == "Shipment"
	assert report.report_type == "Report Builder" and report.module == "Nova Poshta"
