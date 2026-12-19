app_name = "foss_nova_poshta"
app_title = "Nova Poshta Delivery"
app_publisher = "Andrii Tkachenko"
app_description = "Nova Poshta Delivery: Nova Poshta waybills, tracking and shop checkout for ERPNext"
app_email = "foss@foss.ua"
app_license = "AGPL-3.0-or-later"

required_apps = ["erpnext"]

# Every job returns at once while Nova Poshta Settings is switched off.
scheduler_events = {
	"daily_long": ["foss_nova_poshta.jobs.sync_directories"],
	"hourly": ["foss_nova_poshta.tracking.track_shipments"],
}

after_install = "foss_nova_poshta.setup.install.after_install"
after_migrate = "foss_nova_poshta.setup.install.after_migrate"
before_uninstall = "foss_nova_poshta.setup.install.before_uninstall"

# The Nova Poshta block of the order forms, the waybill buttons of the Shipment and the "Delivery" shortcut of the
# sales documents.
doctype_js = {
	"Sales Order": ["public/js/np_order.js", "public/js/np_sales_doc.js"],
	"Quotation": "public/js/np_order.js",
	"Delivery Note": "public/js/np_sales_doc.js",
	"Sales Invoice": "public/js/np_sales_doc.js",
	"Shipment": "public/js/np_shipment.js",
}

doctype_list_js = {"Shipment": "public/js/np_shipment_list.js"}

# The Nova Poshta block of the Webshop cart, through the Shop Delivery app (`foss_shop_delivery`): it loads the script
# on the cart page, opens the block for a rule ticked "Nova Poshta delivery" and refuses the order while the block is
# incomplete. Without that app (or without the shop) this hook is never read.
shop_delivery_carriers = [
	{
		"carrier": "Nova Poshta",
		"applies": "foss_nova_poshta.cart.applies",
		"is_complete": "foss_nova_poshta.cart.is_complete",
		"script": "/assets/foss_nova_poshta/js/np_cart.js",
	}
]

doc_events = {
	"Shipment": {
		"before_validate": "foss_nova_poshta.shipment.before_validate",
		"before_update_after_submit": "foss_nova_poshta.shipment.before_update_after_submit",
		"before_cancel": "foss_nova_poshta.shipment.before_cancel",
	},
}
