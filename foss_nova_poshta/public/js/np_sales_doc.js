// The "Delivery" shortcut of the Sales Order, Delivery Note and Sales Invoice: open the shipment of the document's
// delivery note, or make one with the stock "Create > Shipment" (the Nova Poshta block is filled from the order).
// On the Sales Invoice also a line with its waybill and status.
(() => {
	function open_waybill(frm) {
		frappe
			.call({
				method: "foss_nova_poshta.shipment.waybill_target",
				args: { doctype: frm.doctype, name: frm.doc.name },
				freeze: true,
			})
			.then((r) => {
				const target = r.message || {};
				if (target.shipment) return frappe.set_route("Form", "Shipment", target.shipment);
				if (target.delivery_note) {
					return frappe.model.open_mapped_doc({
						method: "erpnext.stock.doctype.delivery_note.delivery_note.make_shipment",
						source_name: target.delivery_note,
					});
				}
				if ((target.notes || []).length) {
					return frappe.set_route("List", "Delivery Note", { name: ["in", target.notes] });
				}
				frappe.msgprint(__("Create the delivery note first."));
			});
	}

	function refresh(frm) {
		if (frm.doctype === "Sales Invoice" && frm.doc.np_waybill_number) {
			const number = frappe.utils.escape_html(frm.doc.np_waybill_number);
			const status = frappe.utils.escape_html(frm.doc.np_status || "");
			frm.dashboard.add_comment(
				status
					? __("Nova Poshta waybill {0}: {1}", [number, status])
					: __("Nova Poshta waybill {0}", [number]),
				"blue",
				true
			);
		}
		if (frm.doc.docstatus !== 1 || frm.doc.is_return) return;
		// No button while the app is switched off in Nova Poshta Settings.
		frappe.db.get_single_value("Nova Poshta Settings", "enabled").then((on) => {
			if (!on) return;
			const label = frm.doc.np_waybill_number
				? __("Open waybill {0}", [frm.doc.np_waybill_number])
				: __("Create waybill");
			frm.add_custom_button(label, () => open_waybill(frm), __("Delivery"));
		});
	}

	["Sales Order", "Delivery Note", "Sales Invoice"].forEach((doctype) => frappe.ui.form.on(doctype, { refresh }));
})();
