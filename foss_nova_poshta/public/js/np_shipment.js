// Nova Poshta on the Shipment: prefill a new shipment from its order, and the waybill buttons of a submitted one.
(() => {
	const M = "foss_nova_poshta.shipment.";

	function call(frm, method, args, after) {
		return frappe.call({
			method: M + method,
			args: Object.assign({ shipment: frm.doc.name }, args || {}),
			freeze: true,
			callback: (r) => (after ? after(r) : frm.reload_doc()),
		});
	}

	function open_pdf(frm, kind) {
		call(frm, "print_document", { kind }, (r) => {
			if (r.message) window.open(r.message);
			frm.reload_doc();
		});
	}

	function add_buttons(frm) {
		const group = __("Nova Poshta");
		if (!frm.doc.awb_number) {
			frm.add_custom_button(__("Create waybill"), () => call(frm, "create_waybill"), group);
			return;
		}
		frm.add_custom_button(
			__("Update status"),
			() => frappe.call({ method: "foss_nova_poshta.tracking.update_status", args: { shipment: frm.doc.name }, freeze: true }).then(() => frm.reload_doc()),
			group
		);
		frm.add_custom_button(__("Print waybill"), () => open_pdf(frm, "waybill"), group);
		frm.add_custom_button(__("Print sticker"), () => open_pdf(frm, "sticker"), group);
		if ((frm.doc.np_status_code || "1") === "1") {
			frm.add_custom_button(
				__("Delete waybill"),
				() =>
					frappe.confirm(__("Delete the Nova Poshta waybill {0}?", [frm.doc.awb_number]), () =>
						call(frm, "delete_waybill")
					),
				group
			);
		}
	}

	frappe.ui.form.on("Shipment", {
		setup(frm) {
			frm.set_query("np_branch", () => ({
				filters: {
					city: frm.doc.np_city || "",
					disabled: 0,
					branch_type: frm.doc.np_service_type === "To parcel locker" ? "Parcel locker" : ["!=", "Parcel locker"],
				},
			}));
		},
		onload(frm) {
			if (!frm.is_new() || frm.doc.np_service_type || !(frm.doc.shipment_delivery_note || []).length) return;
			frappe.call({ method: M + "prefill", args: { doc: frm.doc } }).then((r) => {
				if (r.message && Object.keys(r.message).length) frm.set_value(r.message);
			});
		},
		refresh(frm) {
			const np = frm.doc.service_provider === "Nova Poshta";
			frm.toggle_display("np_section", np || frm.doc.docstatus === 0);
			if (!np || frm.doc.docstatus !== 1) return;
			// No Nova Poshta button while the app is switched off in Nova Poshta Settings.
			frappe.db.get_single_value("Nova Poshta Settings", "enabled").then((on) => on && add_buttons(frm));
		},
		np_city(frm) {
			frm.set_value("np_branch", "");
		},
		np_service_type(frm) {
			frm.set_value("np_branch", "");
		},
	});
})();
