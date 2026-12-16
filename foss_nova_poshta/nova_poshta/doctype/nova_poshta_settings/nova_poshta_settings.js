frappe.ui.form.on("Nova Poshta Settings", {
	update_directories(frm) {
		frappe.call({
			method: "foss_nova_poshta.nova_poshta.doctype.nova_poshta_settings.nova_poshta_settings.update_directories",
			callback: (r) => r.message && frappe.show_alert({ message: r.message, indicator: "blue" }),
		});
	},
});
