import json
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "foss_nova_poshta" / "nova_poshta" / "print_format"
PRINT_FORMAT = FOLDER / "tovarno_transportna_nakladna" / "tovarno_transportna_nakladna.json"


def load():
	return json.loads(PRINT_FORMAT.read_text(encoding="utf-8"))


def test_the_ttn_is_a_standard_jinja_print_format_of_the_delivery_note():
	doc = load()
	assert doc["name"] == "Товарно-транспортна накладна"
	assert (doc["doc_type"], doc["module"], doc["standard"]) == ("Delivery Note", "Nova Poshta", "Yes")
	assert doc["print_format_type"] == "Jinja" and doc["custom_format"] == 1 and doc["disabled"] == 0


def test_the_layout_has_the_blocks_and_needs_no_custom_field():
	html = load()["html"]
	for text in (
		"Постачальник",
		"Вантажоодержувач",
		"Платник",
		"ТОВАРНО-ТРАНСПОРТНА НАКЛАДНА",
		"Здав",
		"Прийняв",
	):
		assert text in html
	for field in ("transporter_name", "driver_name", "vehicle_no", "lr_no", "lr_date"):
		assert f"doc.{field}" in html
	assert "np_" not in html


def test_no_claim_of_an_approved_form():
	html = load()["html"].lower()
	assert "1-тн" not in html and "затверджен" not in html and "наказ" not in html


def test_the_letter_head_of_the_site_is_printed_unless_switched_off():
	html = load()["html"]
	assert "{%- if letter_head and not no_letterhead %}" in html and "{{ letter_head }}" in html
	assert "{%- if footer and not no_letterhead %}" in html and "{{ footer }}" in html
