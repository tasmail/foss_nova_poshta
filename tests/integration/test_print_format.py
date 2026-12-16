import frappe

from tests.integration import world

NAME = "Товарно-транспортна накладна"


def test_the_ttn_prints_a_delivery_note_with_and_without_transport_fields():
	assert frappe.db.get_value("Print Format", NAME, ["doc_type", "disabled"]) == ("Delivery Note", 0)
	note = world.delivery_note(world.sales_order())
	html = frappe.get_print("Delivery Note", note.name, print_format=NAME)
	assert f"ТОВАРНО-ТРАНСПОРТНА НАКЛАДНА № {note.name}" in html and world.CUSTOMER in html
	assert "Перевізник" not in html and "Здав" in html

	frappe.db.set_value(
		"Delivery Note",
		note.name,
		{"driver_name": "", "vehicle_no": "AA0000AA", "lr_no": "TN-1", "lr_date": note.posting_date},
	)
	html = frappe.get_print("Delivery Note", note.name, print_format=NAME)
	assert "AA0000AA" in html and "TN-1" in html

	pdf = frappe.get_print("Delivery Note", note.name, print_format=NAME, as_pdf=True)
	assert pdf.startswith(b"%PDF")
