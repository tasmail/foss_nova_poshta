"""Our `uk.csv` only fills gaps: no row may give a value for a text (with its context) that Frappe or ERPNext already
translate. A translation applies to the whole site, so an override would change the standard wording on every screen."""

import csv
from pathlib import Path

import frappe
import pytest
from babel.messages.pofile import read_po

from tests.test_cart import STANDARD

CSV = Path(__file__).resolve().parents[2] / "foss_nova_poshta" / "translations" / "uk.csv"


def standard_uk():
	keys = set()
	for app in ("frappe", "erpnext"):
		with open(Path(frappe.get_app_path(app, "locale", "uk.po")), "rb") as handle:
			keys |= {
				f"{m.id}:{m.context}" if m.context else m.id
				for m in read_po(handle)
				if m.string and not m.fuzzy
			}
	return keys


@pytest.mark.skipif(
	frappe.__version__.startswith("15."), reason="the rule is set against the Frappe 16 catalogues"
)
def test_no_row_overrides_a_standard_translation():
	with CSV.open(encoding="utf-8", newline="") as handle:
		ours = {
			f"{row[0]}:{row[2]}" if len(row) > 2 and row[2] else row[0] for row in csv.reader(handle) if row
		}
	standard = standard_uk()
	assert not ours & standard, sorted(ours & standard)
	assert STANDARD <= standard, STANDARD - standard
