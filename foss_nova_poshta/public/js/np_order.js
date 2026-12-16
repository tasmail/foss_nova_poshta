// The Nova Poshta block of the Sales Order and the Quotation: shown only when the chosen Shipping Rule is a Nova Poshta one.
(() => {
	const NP_FIELDS = [
		"np_section", "np_service_type", "np_city", "np_branch", "np_street", "np_house", "np_flat", "np_column",
		"np_recipient_name", "np_recipient_phone", "np_cod", "np_payment_control", "np_waybill_number", "np_status",
	];

	function toggle(frm) {
		const show = (on) => NP_FIELDS.forEach((f) => frm.fields_dict[f] && frm.toggle_display(f, on));
		if (!frm.doc.shipping_rule) return show(false);
		frappe.db.get_value("Shipping Rule", frm.doc.shipping_rule, "np_delivery").then((r) => {
			const on = !!(r.message && r.message.np_delivery);
			show(on);
			if (on && frm.doc.docstatus === 0) {
				if (!frm.doc.np_recipient_name && frm.doc.contact_display) {
					frm.set_value("np_recipient_name", frm.doc.contact_display);
				}
				if (!frm.doc.np_recipient_phone && (frm.doc.contact_mobile || frm.doc.contact_phone)) {
					frm.set_value("np_recipient_phone", frm.doc.contact_mobile || frm.doc.contact_phone);
				}
				if (frm.is_new() && !frm.doc.np_payment_control && frm.doc.company) {
					// The account's default: payment control instead of cash on delivery.
					frappe
						.call({
							method: "foss_nova_poshta.nova_poshta.doctype.nova_poshta_account.nova_poshta_account.order_defaults",
							args: { doctype: frm.doctype, company: frm.doc.company },
						})
						.then((a) => a.message && a.message.payment_control && frm.set_value("np_payment_control", 1));
				}
			}
		});
	}

	const handlers = {
		setup(frm) {
			frm.set_query("np_branch", () => ({
				filters: {
					city: frm.doc.np_city || "",
					disabled: 0,
					branch_type: frm.doc.np_service_type === "To parcel locker" ? "Parcel locker" : ["!=", "Parcel locker"],
				},
			}));
		},
		refresh(frm) {
			toggle(frm);
			if (frm.doctype === "Sales Order" && !frm.is_new() && frm.doc.np_city) {
				frm.add_custom_button(
					__("Estimate delivery"),
					() =>
						frappe.call({
							method: "foss_nova_poshta.actions.estimate",
							args: { doctype: frm.doctype, name: frm.doc.name },
							freeze: true,
						}).then((r) => {
							if (!r.message) return;
							frappe.msgprint({
								title: __("Nova Poshta estimate"),
								message: __("Delivery: {0} UAH. Cash on delivery transfer: {1} UAH. Nothing was saved.", [
									format_number(r.message.cost, null, 2),
									format_number(r.message.cod_fee, null, 2),
								]),
							});
						}),
					__("Nova Poshta")
				);
			}
		},
		shipping_rule: toggle,
		np_city(frm) {
			frm.set_value("np_branch", "");
		},
		np_service_type(frm) {
			frm.set_value("np_branch", "");
		},
		np_cod(frm) {
			if (frm.doc.np_cod) frm.set_value("np_payment_control", 0);
		},
		np_payment_control(frm) {
			if (frm.doc.np_payment_control) frm.set_value("np_cod", 0);
		},
	};
	frappe.ui.form.on("Sales Order", handlers);
	frappe.ui.form.on("Quotation", handlers);
})();
