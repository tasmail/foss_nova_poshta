// Nova Poshta on the Shipment: prefill a new shipment from its order, and the waybill buttons of a submitted one.
(() => {
	const M = "foss_nova_poshta.shipment.";

	function call(frm, method, args, after, full_method) {
		return frappe.call({
			method: full_method || M + method,
			args: Object.assign({ shipment: frm.doc.name }, args || {}),
			freeze: true,
			callback: (r) => {
				if (after) return after(r);
				if (typeof r.message === "string" && r.message.startsWith("/private/files/")) window.open(r.message);
				frm.reload_doc();
			},
		});
	}

	frappe.np_estimate = (doctype, name) =>
		frappe.call({ method: "foss_nova_poshta.actions.estimate", args: { doctype, name }, freeze: true }).then((r) => {
			if (!r.message) return;
			frappe.msgprint({
				title: __("Nova Poshta estimate"),
				message: __("Delivery: {0} UAH. Cash on delivery transfer: {1} UAH. Nothing was saved.", [
					format_number(r.message.cost, null, 2),
					format_number(r.message.cod_fee, null, 2),
				]),
			});
		});

	function open_pdf(frm, kind) {
		call(frm, "print_document", { kind }, (r) => {
			if (r.message) window.open(r.message);
			frm.reload_doc();
		});
	}

	function add_buttons(frm) {
		const group = __("Nova Poshta");
		frm.add_custom_button(
			__("Estimate delivery"),
			() => frappe.np_estimate("Shipment", frm.doc.name),
			group
		);
		if (frm.doc.np_registry_ref) {
			frm.add_custom_button(
				__("Print registry"),
				() => call(frm, "", {}, null, "foss_nova_poshta.actions.print_registry"),
				group
			);
		}
		if (frm.doc.tracking_status === "Delivered" && !frm.doc.np_return_number) {
			frm.add_custom_button(
				__("Create return waybill"),
				() =>
					frappe.confirm(__("Ask Nova Poshta to bring this parcel back to you?"), () =>
						call(frm, "", {}, null, "foss_nova_poshta.actions.create_return")
					),
				group
			);
		}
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

	// The payment line of the shipment: each invoice of its delivery notes, paid in full or what is still to be paid.
	function show_payment(frm) {
		frappe.call({ method: M + "payment_state", args: { shipment: frm.doc.name } }).then((r) => {
			const invoices = r.message || [];
			if (!invoices.length) return;
			const lines = invoices.map((invoice) =>
				invoice.outstanding_amount <= 0
					? __("Invoice {0} is paid in full.", [invoice.name])
					: __("Invoice {0}: {1} to be paid.", [
							invoice.name,
							format_currency(invoice.outstanding_amount, invoice.currency),
					  ])
			);
			const unpaid = invoices.some((invoice) => invoice.outstanding_amount > 0);
			// One comment: a second `add_comment` would replace the first.
			frm.dashboard.add_comment(lines.join("<br>"), unpaid ? "orange" : "green", true);
		});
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
			show_payment(frm);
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
