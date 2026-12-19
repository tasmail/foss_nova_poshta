from foss_nova_poshta.setup.fields import INPUT_FIELDNAMES, custom_fields

RESULTS = {
	"np_waybill_number",
	"np_status",
	"np_status_code",
	"np_last_checked",
	"np_registry_number",
	"np_registry_ref",
	"np_return_number",
	"np_return_status",
	"np_return_code",
}


def by_name(doctype):
	return {f["fieldname"]: f for f in custom_fields()[doctype]}


def test_the_doctypes_that_get_fields():
	assert set(custom_fields()) == {
		"Sales Order",
		"Quotation",
		"Shipping Rule",
		"Shipment",
		"Delivery Note",
		"Sales Invoice",
	}


def test_every_field_has_the_prefix_and_a_place():
	for fields in custom_fields().values():
		for field in fields:
			assert field["fieldname"].startswith("np_") and field["insert_after"]


def test_input_fields_are_copied_and_result_fields_are_not():
	for doctype in ("Sales Order", "Quotation", "Shipment"):
		fields = by_name(doctype)
		for name in INPUT_FIELDNAMES:
			assert not fields[name].get("no_copy")
	for doctype in ("Sales Order", "Shipment", "Delivery Note", "Sales Invoice"):
		for name, field in by_name(doctype).items():
			if name in RESULTS:
				assert field["no_copy"] == 1 and field["read_only"] == 1 and field["allow_on_submit"] == 1


def test_the_quotation_has_no_result_fields():
	assert not RESULTS & set(by_name("Quotation"))


def test_shipment_inputs_can_be_fixed_after_submit():
	fields = by_name("Shipment")
	for name in (*INPUT_FIELDNAMES, "np_payer", "np_payment_method", "np_cod_amount"):
		assert fields[name]["allow_on_submit"] == 1
	assert not by_name("Sales Order")["np_city"].get("allow_on_submit")


def test_the_rule_flag_is_the_only_shipping_rule_field():
	assert list(by_name("Shipping Rule")) == ["np_delivery"]


def test_the_tracking_mail_is_off_and_fires_on_the_waybill_number():
	from foss_nova_poshta.setup.fields import EMAIL_TEMPLATES, notification

	n = notification()
	assert n["enabled"] == 0 and n["event"] == "Value Change" and n["value_changed"] == "awb_number"
	assert n["document_type"] == "Shipment" and n["channel"] == "Email"
	assert set(EMAIL_TEMPLATES) == {"Nova Poshta tracking number (uk)", "Nova Poshta tracking number (en)"}
	for template in EMAIL_TEMPLATES.values():
		assert "{{ doc.awb_number }}" in template["response"] and "apiKey" not in template["response"]


def test_the_invoice_shows_the_waybill_in_its_list():
	fields = by_name("Sales Invoice")
	assert list(fields) == ["np_waybill_number", "np_status"]
	for field in fields.values():
		assert field["in_list_view"] == 1 and field["in_standard_filter"] == 1


def test_every_shipment_input_field_has_a_hint():
	fields = by_name("Shipment")
	for name in (*INPUT_FIELDNAMES, "np_payer", "np_payment_method", "np_cod_amount"):
		assert fields[name]["description"].endswith(".")
