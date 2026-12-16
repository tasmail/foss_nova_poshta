// The list action "Add to Nova Poshta registry" for the selected booked shipments.
(() => {
	const settings = (frappe.listview_settings["Shipment"] = frappe.listview_settings["Shipment"] || {});
	const onload = settings.onload;
	settings.onload = function (listview) {
		if (onload) onload.apply(this, arguments);
		listview.page.add_action_item(__("Add to Nova Poshta registry"), () => {
			const names = listview.get_checked_items(true);
			if (!names.length) return frappe.msgprint(__("Select the shipments first."));
			frappe
				.call({ method: "foss_nova_poshta.actions.add_to_registry", args: { shipments: names }, freeze: true })
				.then((r) => {
					if (!r.message) return;
					let message = __("Registry {0}: {1} shipments added.", [r.message.number, r.message.added]);
					if (r.message.errors.length) message += "<br>" + r.message.errors.map(frappe.utils.escape_html).join("<br>");
					frappe.msgprint(message);
					listview.refresh();
				});
		});
	};
})();
