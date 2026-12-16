app_name = "foss_nova_poshta"
app_title = "Nova Poshta Delivery"
app_publisher = "FOSS-On-Line"
app_description = "Nova Poshta Delivery: Nova Poshta waybills, tracking and shop checkout for ERPNext"
app_email = "foss@foss.ua"
app_license = "mit"

required_apps = ["erpnext"]

# Every job returns at once while Nova Poshta Settings is switched off.
scheduler_events = {
	"daily_long": ["foss_nova_poshta.jobs.sync_directories"],
	"hourly": ["foss_nova_poshta.tracking.track_shipments"],
}

after_install = "foss_nova_poshta.setup.install.after_install"
after_migrate = "foss_nova_poshta.setup.install.after_migrate"
before_uninstall = "foss_nova_poshta.setup.install.before_uninstall"

# The Nova Poshta block of the order forms and the waybill buttons of the Shipment.
doctype_js = {
	"Sales Order": "public/js/np_order.js",
	"Quotation": "public/js/np_order.js",
	"Shipment": "public/js/np_shipment.js",
}

doctype_list_js = {"Shipment": "public/js/np_shipment_list.js"}

doc_events = {
	"Shipment": {
		"before_validate": "foss_nova_poshta.shipment.before_validate",
		"before_update_after_submit": "foss_nova_poshta.shipment.before_update_after_submit",
		"before_cancel": "foss_nova_poshta.shipment.before_cancel",
	},
}
