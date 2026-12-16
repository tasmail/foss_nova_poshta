from foss_nova_poshta.setup.fields import INPUT_FIELDNAMES, custom_fields

RESULTS = {"np_waybill_number", "np_status", "np_status_code", "np_last_checked"}


def by_name(doctype):
	return {f["fieldname"]: f for f in custom_fields()[doctype]}


def test_the_doctypes_that_get_fields():
	assert set(custom_fields()) == {"Sales Order", "Quotation", "Shipping Rule", "Shipment", "Delivery Note"}


def test_every_field_has_the_prefix_and_a_place():
	for fields in custom_fields().values():
		for field in fields:
			assert field["fieldname"].startswith("np_") and field["insert_after"]


def test_input_fields_are_copied_and_result_fields_are_not():
	for doctype in ("Sales Order", "Quotation", "Shipment"):
		fields = by_name(doctype)
		for name in INPUT_FIELDNAMES:
			assert not fields[name].get("no_copy")
	for doctype in ("Sales Order", "Shipment", "Delivery Note"):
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
