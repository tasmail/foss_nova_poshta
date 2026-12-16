"""Integration tests: the DocTypes, jobs and Desk methods on a bench with ERPNext, against a fake Nova Poshta transport.

Run from a bench: `NP_SITE=test_site NP_SITES_PATH=<bench>/sites python -m pytest tests/integration`. They create their own
company, users and documents on the site (names start with `NP Test`/`np-`) and are meant for a throwaway site.
"""

import os

import frappe
import pytest

from tests.fakes import FAKE_KEY, FakeTransport, fixture

SITE = os.environ.get("NP_SITE", "test_site")
SITES_PATH = os.environ.get("NP_SITES_PATH", ".")
COMPANY = "NP Test Company"


@pytest.fixture(scope="session", autouse=True)
def site():
	frappe.init(site=SITE, sites_path=SITES_PATH)
	frappe.connect()
	frappe.set_user("Administrator")
	ensure_company()
	frappe.db.commit()
	yield
	frappe.destroy()


@pytest.fixture(autouse=True)
def clean():
	frappe.set_user("Administrator")
	yield
	frappe.set_user("Administrator")
	frappe.flags.pop("np_transport", None)
	frappe.db.rollback()


def ensure_company():
	if frappe.db.exists("Company", COMPANY):
		return
	frappe.db.set_value("Currency", "UAH", "enabled", 1)
	frappe.get_doc(
		{
			"doctype": "Company",
			"company_name": COMPANY,
			"abbr": "NPT",
			"default_currency": "UAH",
			"country": "Ukraine",
			"chart_of_accounts": "Standard",
		}
	).insert()


def directory_answers():
	return {
		"Address.getCities": fixture("address_getCities"),
		"Address.getWarehouses": lambda props: fixture(
			{
				"841339c7-591a-42e2-8233-7a0a00f0ed6f": "address_getWarehouses_branch",
				"9a68df70-0267-42a8-bb5c-37f427e36ee4": "address_getWarehouses_cargo",
				"f9316480-5f2d-425d-bc2c-ac7cd29decf0": "address_getWarehouses_locker",
			}[props["TypeOfWarehouseRef"]]
		),
		"Counterparty.getCounterparties": fixture("counterparty_getCounterparties"),
		"Counterparty.getCounterpartyContactPersons": fixture("counterparty_getCounterpartyContactPersons"),
		"Counterparty.getCounterpartyAddresses": fixture("counterparty_getCounterpartyAddresses"),
	}


def use_transport(answers=None):
	transport = FakeTransport(answers or directory_answers())
	frappe.flags.np_transport = transport
	return transport


def enable(include_parcel_lockers=1):
	settings = frappe.get_single("Nova Poshta Settings")
	settings.enabled = 1
	settings.include_parcel_lockers = include_parcel_lockers
	settings.save()


def make_account(**values):
	if frappe.db.exists("Nova Poshta Account", COMPANY):
		frappe.delete_doc("Nova Poshta Account", COMPANY, force=True)
	return frappe.get_doc(
		{"doctype": "Nova Poshta Account", "company": COMPANY, "api_key": FAKE_KEY, "enabled": 1, **values}
	).insert()


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}
		).insert()
	user = frappe.get_doc("User", email)
	user.roles = []
	user.add_roles(*roles)
	return email
