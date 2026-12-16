import json
from pathlib import Path

import pytest

DOCTYPES = Path(__file__).resolve().parent.parent / "foss_nova_poshta" / "nova_poshta" / "doctype"
FOLDERS = sorted(p.name for p in DOCTYPES.iterdir() if p.is_dir() and not p.name.startswith("__"))


def load(folder):
	return json.loads((DOCTYPES / folder / f"{folder}.json").read_text())


def test_only_the_settings_account_and_directories_exist():
	assert FOLDERS == [
		"nova_poshta_account",
		"nova_poshta_branch",
		"nova_poshta_city",
		"nova_poshta_settings",
	]


@pytest.mark.parametrize("folder", ["nova_poshta_settings", "nova_poshta_account"])
def test_settings_and_account_belong_to_system_and_stock_managers(folder):
	assert {p["role"] for p in load(folder)["permissions"]} == {"System Manager", "Stock Manager"}


def test_the_key_is_a_password_field():
	fields = {f["fieldname"]: f for f in load("nova_poshta_account")["fields"]}
	assert fields["api_key"]["fieldtype"] == "Password"
	assert fields["company"]["unique"] == 1
	assert not [f for f in fields if "key" in f and f != "api_key"]


@pytest.mark.parametrize("folder", ["nova_poshta_city", "nova_poshta_branch"])
def test_the_directories_are_read_only(folder):
	doc = load(folder)
	assert doc["in_create"] == 1 and doc["read_only"] == 1
	assert all(f.get("read_only") == 1 for f in doc["fields"])
	for permission in doc["permissions"]:
		assert set(permission) == {"role", "read"}


def test_the_settings_switch_is_off_by_default():
	fields = {f["fieldname"]: f for f in load("nova_poshta_settings")["fields"]}
	assert fields["enabled"]["default"] == "0" and fields["include_parcel_lockers"]["default"] == "1"
