import pytest

from foss_nova_poshta.np_api import services
from foss_nova_poshta.np_api.client import Client, NovaPoshtaError
from tests.fakes import FAKE_KEY, FakeTransport, fixture

WAYBILL = "00000000-0000-4000-8000-000000000401"


def client(**answers):
	return Client(FAKE_KEY, transport=FakeTransport(answers))


def test_a_registry_of_the_selected_waybills():
	t = FakeTransport({"ScanSheet.insertDocuments": fixture("scansheet_insertDocuments")})
	result = services.add_to_registry(Client(FAKE_KEY, transport=t), [WAYBILL], "16.12.2026")
	assert result == {
		"ref": "00000000-0000-4000-8000-000000000501",
		"number": "105-00000001",
		"added": [WAYBILL],
		"errors": [],
	}
	assert t.calls("ScanSheet.insertDocuments") == [{"DocumentRefs": [WAYBILL], "Date": "16.12.2026"}]


def test_a_waybill_the_carrier_refuses_is_not_added():
	answer = fixture("scansheet_insertDocuments")
	answer["data"][0]["Data"]["Warnings"] = [
		{"Ref": "other", "Warning": "Document in registry", "ScanSheetNumber": "105-9"}
	]
	result = services.add_to_registry(
		client(**{"ScanSheet.insertDocuments": answer}), [WAYBILL, "other"], "d"
	)
	assert result["added"] == [WAYBILL] and result["errors"] == ["Document in registry"]


def test_no_registry_made():
	answer = {"success": True, "data": [{"Errors": [{"Error": "Реєстр не знайдений"}, "plain"]}]}
	with pytest.raises(NovaPoshtaError, match="Реєстр не знайдений; plain"):
		services.add_to_registry(client(**{"ScanSheet.insertDocuments": answer}), [WAYBILL], "d")
	with pytest.raises(NovaPoshtaError, match="no answer"):
		services.add_to_registry(
			client(**{"ScanSheet.insertDocuments": {"success": True, "data": []}}), [WAYBILL], "d"
		)


def test_the_registry_print_address_keeps_the_key_out():
	url = services.registry_print_url("00000000-0000-4000-8000-000000000501")
	assert "printScanSheet/refs[]/00000000-0000-4000-8000-000000000501" in url and url.endswith(
		"apiKey/{key}"
	)
	for bad in ("", "a/b", "{key}"):
		with pytest.raises(NovaPoshtaError):
			services.registry_print_url(bad)


def test_the_estimate_with_cash_on_delivery():
	t = FakeTransport({"InternetDocument.getDocumentPrice": fixture("internetdocument_getDocumentPrice")})
	result = services.estimate(
		Client(FAKE_KEY, transport=t),
		city_sender="a",
		city_recipient="b",
		weight=2.5,
		seats=2,
		cost=1499.6,
		service_type="WarehouseWarehouse",
		cargo_type="Parcel",
		cod_amount=1000,
	)
	assert result == {"cost": 97.5, "cod_fee": 50.0}
	(call,) = t.calls("InternetDocument.getDocumentPrice")
	assert call == {
		"CitySender": "a",
		"CityRecipient": "b",
		"Weight": "2.5",
		"ServiceType": "WarehouseWarehouse",
		"Cost": "1500",
		"CargoType": "Parcel",
		"SeatsAmount": "2",
		"RedeliveryCalculate": {"CargoType": "Money", "Amount": "1000"},
	}


def test_the_estimate_without_cash_on_delivery_and_its_errors():
	t = FakeTransport({"InternetDocument.getDocumentPrice": {"success": True, "data": []}})
	kwargs = {
		"weight": 0,
		"seats": 0,
		"cost": 0,
		"service_type": "WarehouseDoors",
		"cargo_type": "",
		"cod_amount": 0,
	}
	with pytest.raises(NovaPoshtaError, match="did not return a price"):
		services.estimate(Client(FAKE_KEY, transport=t), city_sender="a", city_recipient="b", **kwargs)
	(call,) = t.calls("InternetDocument.getDocumentPrice")
	assert "RedeliveryCalculate" not in call and call["Weight"] == "0.1" and call["SeatsAmount"] == "1"
	with pytest.raises(NovaPoshtaError, match="city"):
		services.estimate(Client(FAKE_KEY, transport=t), city_sender="", city_recipient="b", **kwargs)


def test_a_return_order_to_the_sender():
	t = FakeTransport(
		{
			"AdditionalService.CheckPossibilityCreateReturn": fixture(
				"additionalservice_CheckPossibilityCreateReturn"
			),
			"AdditionalService.save": fixture("additionalservice_save"),
		}
	)
	assert services.create_return(Client(FAKE_KEY, transport=t), "20400000000001") == {
		"number": "102-00000001",
		"ref": "00000000-0000-4000-8000-000000000602",
	}
	(save,) = t.calls("AdditionalService.save")
	assert save["OrderType"] == "orderCargoReturn" and save["IntDocNumber"] == "20400000000001"
	assert save["ReturnAddressRef"] == "00000000-0000-4000-8000-000000000601"


def test_a_return_that_is_not_possible_or_not_answered():
	no = {"AdditionalService.CheckPossibilityCreateReturn": {"success": True, "data": [{}]}}
	with pytest.raises(NovaPoshtaError, match="does not allow"):
		services.create_return(client(**no), "1")
	empty = {
		"AdditionalService.CheckPossibilityCreateReturn": fixture(
			"additionalservice_CheckPossibilityCreateReturn"
		),
		"AdditionalService.save": {"success": True, "data": []},
	}
	with pytest.raises(NovaPoshtaError, match="return order"):
		services.create_return(client(**empty), "1")
