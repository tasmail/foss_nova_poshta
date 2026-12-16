import pytest

from foss_nova_poshta.np_api import waybill
from foss_nova_poshta.np_api.client import Client, NovaPoshtaError
from tests.fakes import FAKE_KEY, FakeTransport, fixture

SENDER = {
	"city_ref": "00000000-0000-4000-8000-000000000101",
	"sender_ref": "00000000-0000-4000-8000-000000000301",
	"contact_ref": "00000000-0000-4000-8000-000000000311",
	"phone": "380000000001",
	"pickup": waybill.AT_BRANCH,
	"branch_ref": "00000000-0000-4000-8000-000000000201",
	"address_ref": "00000000-0000-4000-8000-000000000321",
}
RECIPIENT = {
	"service_type": waybill.TO_BRANCH,
	"city_name": "Казкове",
	"area": "Казкова",
	"branch_number": "2",
	"street": "",
	"house": "",
	"flat": "",
	"name": "Вигаданенко  Петро",
	"phone": "+38 (000) 000-00-02",
}
BOX = {"width": 20, "length": 20, "height": 5, "weight": 0.5}


def shipment(**extra):
	return {
		"payer": "Recipient",
		"payment_method": "Cash",
		"cargo_type": "Parcel",
		"description": "Книги",
		"cost": 1499.6,
		"date": "16.12.2026",
		"parcels": [{"width": 30, "length": 20, "height": 10, "weight": 2, "count": 2}],
		"box": BOX,
		"cod": 1,
		"payment_control": 0,
		"cod_amount": 1000,
		**extra,
	}


def build(sender=None, recipient=None, **extra):
	return waybill.build_save(
		{**SENDER, **(sender or {})}, {**RECIPIENT, **(recipient or {})}, shipment(**extra)
	)


def test_a_branch_waybill():
	p = build()
	assert p["NewAddress"] == "1" and p["ServiceType"] == "WarehouseWarehouse"
	assert p["RecipientAddressName"] == "2" and p["RecipientHouse"] == "" and p["RecipientFlat"] == ""
	assert p["RecipientName"] == "Вигаданенко Петро" and p["RecipientsPhone"] == "380000000002"
	assert p["RecipientType"] == "PrivatePerson" and p["RecipientCityName"] == "Казкове"
	assert p["SenderAddress"] == SENDER["branch_ref"] and p["Cost"] == "1500"
	assert p["SeatsAmount"] == "2" and p["Weight"] == "4" and p["VolumeGeneral"] == "0.012"
	assert p["OptionsSeat"][0] == {
		"volumetricVolume": "0.006",
		"volumetricWidth": "30",
		"volumetricLength": "20",
		"volumetricHeight": "10",
		"weight": "2",
	}
	assert p["BackwardDeliveryData"] == [
		{"PayerType": "Recipient", "CargoType": "Money", "RedeliveryString": "1000"}
	]
	assert "AfterpaymentOnGoodsCost" not in p and "apiKey" not in p


def test_a_door_waybill_from_the_sender_address():
	p = build(
		sender={"pickup": waybill.FROM_ADDRESS},
		recipient={
			"service_type": waybill.TO_DOOR,
			"street": "Уявна",
			"house": "7",
			"flat": "3",
			"branch_number": "",
		},
	)
	assert p["ServiceType"] == "DoorsDoors" and p["SenderAddress"] == SENDER["address_ref"]
	assert (p["RecipientAddressName"], p["RecipientHouse"], p["RecipientFlat"]) == ("Уявна", "7", "3")


def test_a_parcel_locker_without_sizes_takes_the_default_box():
	p = build(recipient={"service_type": waybill.TO_LOCKER}, parcels=[{"weight": 0, "count": 1}])
	assert p["ServiceType"] == "WarehouseWarehouse"
	assert p["OptionsSeat"] == [
		{
			"volumetricVolume": "0.002",
			"volumetricWidth": "20",
			"volumetricLength": "20",
			"volumetricHeight": "5",
			"weight": "0.5",
		}
	]


def test_payment_control_instead_of_cash_on_delivery():
	p = build(cod=0, payment_control=1, payment_method="Non-cash")
	assert p["AfterpaymentOnGoodsCost"] == "1000" and "BackwardDeliveryData" not in p
	assert p["PaymentMethod"] == "NonCash"


def test_nothing_to_collect_sends_no_cash_on_delivery():
	assert "BackwardDeliveryData" not in build(cod_amount=0)
	assert "BackwardDeliveryData" not in build(cod=0)


def test_an_empty_description_gets_a_neutral_one():
	assert build(description="  ")["Description"] == "Товари"


@pytest.mark.parametrize(
	("change", "message"),
	[
		({"recipient": {"service_type": "By air"}}, "how the parcel is delivered"),
		({"recipient": {"city_name": ""}}, "city"),
		({"recipient": {"service_type": waybill.TO_DOOR, "street": ""}}, "street"),
		({"recipient": {"branch_number": ""}}, "branch"),
		({"sender": {"contact_ref": ""}}, "Load the sender"),
		({"sender": {"branch_ref": ""}}, "sender branch"),
		({"cod": 1, "payment_control": 1}, "not both"),
		({"cod": 0, "payment_control": 1, "cod_amount": 0}, "Payment control needs"),
		({"cost": 0}, "declared value"),
		({"parcels": []}, "at least one parcel"),
		({"parcels": [{"weight": 0}], "box": {}}, "weight"),
		({"recipient": {"name": "Petro Vygadanenko"}}, "Ukrainian letters"),
		({"recipient": {"name": "Петро"}}, "two words"),
		({"recipient": {"phone": "12345"}}, "phone"),
	],
)
def test_what_is_refused(change, message):
	sender, recipient = change.pop("sender", None), change.pop("recipient", None)
	with pytest.raises(NovaPoshtaError, match=message):
		build(sender, recipient, **change)


def test_names_with_apostrophes_and_hyphens_pass():
	assert waybill.check_recipient_name("Дем'яненко Анна-Марія") == "Дем'яненко Анна-Марія"


def test_phones():
	assert waybill.normalize_phone("050 000 00 00") == "380500000000"
	assert waybill.normalize_phone("380000000003") == "380000000003"


def test_cod_amount_subtracts_each_advance_once():
	notes = [(600, "SO-1"), (400, "SO-1"), (500, "SO-2"), (100, None)]
	assert waybill.cod_amount(notes, {"SO-1": 300, "SO-2": 0}) == 1300


def test_seats_with_a_count_of_zero_count_once():
	assert len(waybill.seats([{"weight": 1, "count": 0, "width": 1, "length": 1, "height": 1}], BOX)) == 1


def test_a_weight_that_is_not_a_number():
	with pytest.raises(NovaPoshtaError):
		waybill.seats([{"weight": "heavy"}], {})


def test_the_answer_of_save():
	data = fixture("internetdocument_save")["data"]
	assert waybill.parse_saved(data) == {
		"ref": "00000000-0000-4000-8000-000000000401",
		"number": "20400000000001",
		"cost": 95.0,
	}
	with pytest.raises(NovaPoshtaError):
		waybill.parse_saved([{"Ref": "x"}])


def test_tracking_and_print_addresses_keep_the_key_out():
	assert waybill.tracking_url("20400000000001").endswith("cargo_number=20400000000001")
	url = waybill.print_url("sticker", "20400000000001")
	assert "printMarking100x100/orders[]/20400000000001" in url and url.endswith("apiKey/{key}")
	with pytest.raises(NovaPoshtaError):
		waybill.print_url("waybill", "1/../x")


def test_the_pdf_is_fetched_with_the_key_on_the_server_only():
	seen = []

	def pdf(url, timeout):
		seen.append(url)
		return b"%PDF-1.4 fake"

	client = Client(FAKE_KEY, transport=FakeTransport(), pdf_transport=pdf)
	assert client.pdf(waybill.print_url("waybill", "20400000000001")).startswith(b"%PDF")
	assert seen[0].endswith(f"apiKey/{FAKE_KEY}")


def test_a_non_pdf_answer_is_an_error_without_the_key():
	client = Client(
		FAKE_KEY, transport=FakeTransport(), pdf_transport=lambda url, timeout: b"<html>login</html>"
	)
	with pytest.raises(NovaPoshtaError) as caught:
		client.pdf(waybill.print_url("waybill", "1"))
	assert FAKE_KEY not in caught.value.message


@pytest.mark.parametrize(
	("service", "branch", "message"),
	[
		({"service_type": waybill.TO_BRANCH, "city": "c"}, None, "Choose"),
		(
			{"service_type": waybill.TO_BRANCH, "city": "c"},
			{"city": "d", "branch_type": "Branch"},
			"not in the chosen city",
		),
		({"service_type": waybill.TO_BRANCH, "city": "c"}, {"city": "c", "disabled": 1}, "closed"),
		({"service_type": waybill.TO_LOCKER, "city": "c"}, {"city": "c", "branch_type": "Branch"}, "type"),
		(
			{"service_type": waybill.TO_BRANCH, "city": "c"},
			{"city": "c", "branch_type": "Parcel locker"},
			"type",
		),
	],
)
def test_check_branch_refuses(service, branch, message):
	with pytest.raises(NovaPoshtaError, match=message):
		waybill.check_branch(service, branch)


def test_check_branch_accepts():
	waybill.check_branch({"service_type": waybill.TO_DOOR}, None)
	waybill.check_branch(
		{"service_type": waybill.TO_BRANCH, "city": "c"}, {"city": "c", "branch_type": "Cargo branch"}
	)
	waybill.check_branch(
		{"service_type": waybill.TO_LOCKER, "city": "c"}, {"city": "c", "branch_type": "Parcel locker"}
	)


def test_the_http_pdf_transport(monkeypatch):
	import requests

	from foss_nova_poshta.np_api import client as client_module

	class Response:
		def __init__(self, status, content):
			self.status_code, self.content = status, content

	monkeypatch.setattr(requests, "get", lambda url, timeout: Response(200, b"%PDF"))
	assert client_module.http_pdf("u", 1) == b"%PDF"
	monkeypatch.setattr(requests, "get", lambda url, timeout: Response(302, b"x"))
	assert client_module.http_pdf("u", 1) == b""

	def fail(url, timeout):
		raise requests.Timeout(f"timeout for {url}")

	monkeypatch.setattr(requests, "get", fail)
	with pytest.raises(NovaPoshtaError) as caught:
		client_module.http_pdf("https://x/apiKey/secret", 1)
	assert "secret" not in caught.value.message and caught.value.__cause__ is None
