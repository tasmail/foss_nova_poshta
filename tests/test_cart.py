import pytest

from foss_nova_poshta.np_api import cart
from foss_nova_poshta.np_api.client import NovaPoshtaError

BRANCH = {"branch_type": "Branch", "city": "c", "disabled": 0}


def test_only_the_writable_fields_survive():
	values = cart.clean_values({"np_city": " c ", "grand_total": 1, "party_name": "x", "np_flat": "y" * 500})
	assert set(values) == set(cart.WRITABLE)
	assert values["np_city"] == "c" and len(values["np_flat"]) == 140 and values["np_branch"] == ""


def test_a_complete_branch_and_door_block():
	cart.check_values({"np_service_type": "To branch", "np_city": "c", "np_branch": "b"}, BRANCH)
	cart.check_values(
		{"np_service_type": "To the door", "np_city": "c", "np_street": "s", "np_house": "1"}, None
	)
	assert cart.is_complete({"np_service_type": "To branch", "np_city": "c", "np_branch": "b"})
	assert cart.is_complete(
		{"np_service_type": "To the door", "np_city": "c", "np_street": "s", "np_house": "1"}
	)


@pytest.mark.parametrize(
	("values", "branch"),
	[
		({"np_service_type": "", "np_city": "c"}, BRANCH),
		({"np_service_type": "To the door", "np_city": "c", "np_street": "s"}, None),
		({"np_service_type": "To branch", "np_city": "other"}, BRANCH),
		({"np_service_type": "To parcel locker", "np_city": "c"}, BRANCH),
		(
			{
				"np_service_type": "To branch",
				"np_city": "c",
				"np_branch": "b",
				"np_recipient_name": "Petro Vygadanenko",
			},
			BRANCH,
		),
		(
			{
				"np_service_type": "To branch",
				"np_city": "c",
				"np_branch": "b",
				"np_recipient_phone": "+49 30 1234567",
			},
			BRANCH,
		),
	],
)
def test_an_incomplete_or_inconsistent_block_is_refused(values, branch):
	with pytest.raises(NovaPoshtaError):
		cart.check_values(values, branch)


def test_incomplete_blocks_cannot_be_placed():
	assert not cart.is_complete({})
	assert not cart.is_complete({"np_service_type": "To branch", "np_city": "c"})
	assert not cart.is_complete({"np_service_type": "To the door", "np_city": "c", "np_street": "s"})


def test_a_query_needs_two_characters():
	assert cart.query_text(" К ") == "" and cart.query_text("Ки") == "Ки"


def test_the_estimate_cache_key():
	assert cart.estimate_cache_key("a", "b", 1.04, "WarehouseWarehouse", 999.6).endswith(
		":a:b:1.0:WarehouseWarehouse:1000"
	)


def test_the_recipient_is_stored_as_a_waybill_takes_it():
	values = {
		"np_service_type": "To branch",
		"np_city": "c",
		"np_branch": "b",
		"np_recipient_name": " Вигаданенко   Петро ",
		"np_recipient_phone": "050 000 00 02",
	}
	cart.check_values(values, BRANCH)
	assert (values["np_recipient_name"], values["np_recipient_phone"]) == (
		"Вигаданенко Петро",
		"380500000002",
	)


def test_every_text_of_the_cart_script_is_sent_translated():
	import csv
	import re
	from pathlib import Path

	app = Path(cart.__file__).parents[1]
	script = (app / "public" / "js" / "np_cart.js").read_text(encoding="utf-8")
	used = set(re.findall(r'\b(?:t|field)\(\s*"([^"]+)"', script))
	assert used == set(cart.CART_TEXTS)
	translated = {row[0] for row in csv.reader((app / "translations" / "uk.csv").open(encoding="utf-8"))}
	assert set(cart.CART_TEXTS) <= translated | STANDARD
	assert not translated & STANDARD


# Texts of the cart script that Frappe or ERPNext translate: our file must not give them another value
# (tests/integration/test_translations.py).
STANDARD = {"City", "Recipient"}


def test_the_cart_script_uses_no_desk_only_helper():
	"""A website page has no Desk boot data: `format_number` and `format_currency` throw there."""
	from pathlib import Path

	script = Path(__file__).resolve().parent.parent / "foss_nova_poshta" / "public" / "js" / "np_cart.js"
	text = script.read_text(encoding="utf-8")
	assert "format_number(" not in text and "format_currency(" not in text
	assert "r.message.cost_text" in text
