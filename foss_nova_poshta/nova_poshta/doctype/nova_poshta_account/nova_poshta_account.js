const NP_LOAD_SENDER = "foss_nova_poshta.nova_poshta.doctype.nova_poshta_account.nova_poshta_account.load_sender";

frappe.ui.form.on("Nova Poshta Account", {
	setup(frm) {
		frm.set_query("sender_branch", () => ({ filters: { city: frm.doc.sender_city || "", disabled: 0 } }));
	},
	sender_city(frm) {
		frm.set_value("sender_branch", "");
	},
	load_sender(frm) {
		if (frm.is_dirty() || frm.is_new()) {
			frappe.msgprint(__("Save the account first."));
			return;
		}
		const load = (counterparty_ref) =>
			frappe.call({
				method: NP_LOAD_SENDER,
				args: { account: frm.doc.name, counterparty_ref },
				freeze: true,
				callback: (r) => {
					if (r.message && r.message.choices) {
						frappe.prompt(
							{
								fieldname: "sender",
								fieldtype: "Select",
								label: __("Sender"),
								reqd: 1,
								options: r.message.choices.map((c) => ({ value: c.ref, label: c.name })),
							},
							(values) => load(values.sender),
							__("Choose the sender")
						);
					} else {
						frm.reload_doc();
					}
				},
			});
		load();
	},
});
