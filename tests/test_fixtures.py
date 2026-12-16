"""The stored answers are fiction: fake references, fictional phones, no key."""

import json
import re

import pytest

from foss_nova_poshta.np_api.directories import BRANCH_TYPES
from tests.fakes import FIXTURES

FAKE_REF = re.compile(r"^00000000-0000-4000-8000-[0-9a-f]{12}$")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
# The carrier's public constants (branch types, return reasons) are not data of anyone.
PUBLIC_REFS = set(BRANCH_TYPES) | {
	"49754eb2-a9e1-11e3-9fa0-0050568002cf",
	"49754ec8-a9e1-11e3-9fa0-0050568002cf",
}
FICTION_PHONES = {f"38000000000{n}" for n in range(10)}
FILES = sorted(FIXTURES.glob("*.json"))


def strings(value):
	if isinstance(value, dict):
		for key, item in value.items():
			yield str(key)
			yield from strings(item)
	elif isinstance(value, list):
		for item in value:
			yield from strings(item)
	elif value is not None:
		yield str(value)


def test_there_are_fixtures():
	assert len(FILES) >= 5


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_a_fixture_holds_no_real_reference_phone_or_key(path):
	text = path.read_text(encoding="utf-8")
	answer = json.loads(text)
	assert "apiKey" not in text
	assert not re.search(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", text, re.IGNORECASE), (
		"a 32-hex string looks like a key"
	)
	for value in strings(answer):
		for found in UUID.findall(value):
			assert FAKE_REF.match(found) or found in PUBLIC_REFS, found
		for phone in re.findall(r"\+?380\d{9}", value):
			assert phone.lstrip("+") in FICTION_PHONES, phone


def test_the_check_catches_a_real_looking_reference_and_phone():
	bad = {"Ref": "8d5a980d-391c-11dd-90d9-001a92567626", "Phones": "+380501234567"}
	values = list(strings(bad))
	assert any(not FAKE_REF.match(u) and u not in PUBLIC_REFS for v in values for u in UUID.findall(v))
	assert any(p.lstrip("+") not in FICTION_PHONES for v in values for p in re.findall(r"\+?380\d{9}", v))
