import frappe
import pytest

from foss_nova_poshta import jobs
from foss_nova_poshta.nova_poshta.doctype.nova_poshta_account import nova_poshta_account
from foss_nova_poshta.nova_poshta.doctype.nova_poshta_settings import nova_poshta_settings
from tests.fakes import FAKE_KEY, fixture
from tests.integration.conftest import (
	COMPANY,
	directory_answers,
	enable,
	make_account,
	make_user,
	use_transport,
)

CITY_A = "00000000-0000-4000-8000-000000000101"
LOCKER = "00000000-0000-4000-8000-000000000221"


def test_nothing_runs_while_switched_off():
	settings = frappe.get_single("Nova Poshta Settings")
	settings.enabled = 0
	settings.save()
	make_account()
	transport = use_transport()
	jobs.sync_directories()
	assert transport.requests == []


def test_the_sync_writes_cities_and_branches_and_disables_what_is_gone():
	enable()
	make_account()
	use_transport()
	jobs.sync_directories()
	assert frappe.db.get_value("Nova Poshta City", CITY_A, "city_name") == "Вигадане"
	branch = frappe.db.get_value(
		"Nova Poshta Branch", LOCKER, ["branch_type", "city", "disabled"], as_dict=True
	)
	assert branch == {"branch_type": "Parcel locker", "city": CITY_A, "disabled": 0}
	assert frappe.db.get_single_value("Nova Poshta Settings", "last_directory_sync")

	enable(include_parcel_lockers=0)
	transport = use_transport()
	jobs.sync_directories()
	assert frappe.db.get_value("Nova Poshta Branch", LOCKER, "disabled") == 1
	assert frappe.db.count("Nova Poshta Branch", {"disabled": 0}) == 3
	assert all(r["apiKey"] == FAKE_KEY for r in transport.requests)

	enable()
	use_transport()
	jobs.sync_directories()
	assert frappe.db.get_value("Nova Poshta Branch", LOCKER, "disabled") == 0


def test_load_sender_stores_the_sender_and_never_returns_the_key():
	enable()
	make_account(pickup_from="09:00:00", pickup_to="17:00:00")
	use_transport()
	answer = nova_poshta_account.load_sender(COMPANY)
	assert answer == {"loaded": 1}
	account = frappe.get_doc("Nova Poshta Account", COMPANY)
	assert account.sender_name == "ФОП Вигаданий Іван" and account.sender_phone == "380000000001"
	assert FAKE_KEY not in frappe.as_json(account.as_dict())
	assert account.get_password("api_key") == FAKE_KEY


def test_load_sender_with_several_senders_offers_a_choice():
	enable()
	make_account()
	answers = directory_answers()
	answers["Counterparty.getCounterparties"] = fixture("counterparty_getCounterparties_two")
	use_transport(answers)
	assert len(nova_poshta_account.load_sender(COMPANY)["choices"]) == 2
	nova_poshta_account.load_sender(COMPANY, "00000000-0000-4000-8000-000000000302")
	assert frappe.db.get_value("Nova Poshta Account", COMPANY, "sender_name") == "ТОВ Казка"


def test_a_carrier_error_is_shown_in_plain_words():
	enable()
	make_account()
	answers = directory_answers()
	answers["Counterparty.getCounterparties"] = fixture("error_user_undefined")
	use_transport(answers)
	with pytest.raises(frappe.ValidationError, match="User is undefined"):
		nova_poshta_account.load_sender(COMPANY)


def test_a_user_without_the_right_is_refused():
	enable()
	make_account()
	use_transport()
	frappe.set_user(make_user("np-sales@example.com", ["Sales User"]))
	with pytest.raises(frappe.PermissionError):
		nova_poshta_account.load_sender(COMPANY)
	with pytest.raises(frappe.PermissionError):
		nova_poshta_settings.update_directories()


def test_the_sender_branch_must_be_in_the_sender_city():
	enable()
	use_transport()
	make_account()
	jobs.sync_directories()
	with pytest.raises(frappe.ValidationError):
		make_account(sender_city="00000000-0000-4000-8000-000000000102", sender_branch=LOCKER)


def test_an_empty_answer_keeps_the_stored_directories():
	enable()
	make_account()
	use_transport()
	jobs.sync_directories()
	answers = directory_answers()
	answers["Address.getWarehouses"] = {"success": True, "data": []}
	use_transport(answers)
	jobs.sync_directories()
	assert frappe.db.count("Nova Poshta Branch", {"disabled": 0}) == 4
	answers["Address.getCities"] = {"success": True, "data": []}
	use_transport(answers)
	jobs.sync_directories()
	assert frappe.db.count("Nova Poshta City") >= 2
