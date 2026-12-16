import frappe

from tests.integration import world

NAME = "Товарно-транспортна накладна"


def render(name):
	"""The print format body for a delivery note (CI has no built assets for the print page or the PDF)."""
	template = frappe.db.get_value("Print Format", NAME, "html")
	return frappe.render_template(template, {"doc": frappe.get_doc("Delivery Note", name)})


def test_the_ttn_prints_a_delivery_note_with_and_without_transport_fields():
	assert frappe.db.get_value("Print Format", NAME, ["doc_type", "disabled"]) == ("Delivery Note", 0)
	note = world.delivery_note(world.sales_order())
	html = render(note.name)
	assert f"ТОВАРНО-ТРАНСПОРТНА НАКЛАДНА № {note.name}" in html and world.CUSTOMER in html
	assert "Перевізник" not in html and "Здав" in html

	frappe.db.set_value(
		"Delivery Note",
		note.name,
		{
			"driver_name": "<b>Вигаданий</b>",
			"vehicle_no": "AA0000AA",
			"lr_no": "TN-1",
			"lr_date": note.posting_date,
		},
	)
	html = render(note.name)
	assert "AA0000AA" in html and "TN-1" in html and "&lt;b&gt;Вигаданий&lt;/b&gt;" in html


def test_markup_in_an_address_prints_as_text():
	note = world.delivery_note(world.sales_order())
	frappe.db.set_value(
		"Delivery Note", note.name, "address_display", "вул. &lt;img src=x onerror=alert(1)&gt;<br>Київ"
	)
	html = render(note.name)
	assert "<img" not in html and "&lt;img src=x onerror=alert(1)&gt;" in html and "вул. " in html
