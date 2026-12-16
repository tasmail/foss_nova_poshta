import pytest

from foss_nova_poshta.np_api import directories
from foss_nova_poshta.np_api.client import Client, NovaPoshtaError
from tests.fakes import FAKE_KEY, FakeTransport, fixture

TYPE_FIXTURES = {
	"841339c7-591a-42e2-8233-7a0a00f0ed6f": "address_getWarehouses_branch",
	"9a68df70-0267-42a8-bb5c-37f427e36ee4": "address_getWarehouses_cargo",
	"f9316480-5f2d-425d-bc2c-ac7cd29decf0": "address_getWarehouses_locker",
}


def transport(**extra):
	return FakeTransport(
		{
			"Address.getCities": fixture("address_getCities"),
			"Address.getWarehouses": lambda p: fixture(TYPE_FIXTURES[p["TypeOfWarehouseRef"]]),
			"Counterparty.getCounterparties": fixture("counterparty_getCounterparties"),
			"Counterparty.getCounterpartyContactPersons": fixture(
				"counterparty_getCounterpartyContactPersons"
			),
			"Counterparty.getCounterpartyAddresses": fixture("counterparty_getCounterpartyAddresses"),
			**extra,
		}
	)


def test_cities_become_rows():
	rows = list(directories.city_rows(Client(FAKE_KEY, transport=transport())))
	assert rows[0] == {
		"name": "00000000-0000-4000-8000-000000000101",
		"city_name": "Вигадане",
		"area": "Вигадана",
		"settlement_type": "місто",
		"city_id": "9001",
	}
	assert len(rows) == 2


def test_rows_without_a_reference_are_skipped():
	t = FakeTransport(
		{
			"Address.getCities": {"success": True, "data": [{"Description": "x"}]},
			"Address.getWarehouses": {"success": True, "data": [{"Ref": "r"}, {"CityRef": "c"}]},
		}
	)
	c = Client(FAKE_KEY, transport=t)
	assert list(directories.city_rows(c)) == [] and list(directories.branch_rows(c)) == []


def test_branches_of_the_three_types_with_lockers():
	t = transport()
	rows = list(directories.branch_rows(Client(FAKE_KEY, transport=t), include_parcel_lockers=True))
	assert {r["branch_type"] for r in rows} == {"Branch", "Cargo branch", "Parcel locker"}
	locker = next(r for r in rows if r["branch_type"] == "Parcel locker")
	assert locker["number"] == "4001" and locker["max_weight"] == 20.0 and locker["disabled"] == 0
	assert all(c["Page"] == "1" and c["Limit"] == "500" for c in t.calls("Address.getWarehouses"))


def test_parcel_lockers_are_not_asked_for_when_switched_off():
	t = transport()
	rows = list(directories.branch_rows(Client(FAKE_KEY, transport=t), include_parcel_lockers=False))
	assert "Parcel locker" not in {r["branch_type"] for r in rows}
	assert len(t.calls("Address.getWarehouses")) == 2


def test_a_weight_that_is_not_a_number_is_zero():
	t = FakeTransport(
		{
			"Address.getWarehouses": {
				"success": True,
				"data": [{"Ref": "r", "CityRef": "c", "TotalMaxWeightAllowed": "?"}],
			}
		}
	)
	rows = list(directories.branch_rows(Client(FAKE_KEY, transport=t), include_parcel_lockers=False))
	assert rows[0]["max_weight"] == 0.0


def test_plan_sync_inserts_updates_and_disables():
	fields = ("description", "max_weight", "disabled")
	existing = {
		"a": {"description": "A", "max_weight": 30, "disabled": 0},
		"b": {"description": "B", "max_weight": 30, "disabled": 1},
		"gone": {"description": "G", "max_weight": 0, "disabled": 0},
		"gone-before": {"description": "H", "max_weight": 0, "disabled": 1},
	}
	incoming = [
		{"name": "a", "description": "A", "max_weight": 30.0, "disabled": 0},
		{"name": "b", "description": "B2", "max_weight": 30.0, "disabled": 0},
		{"name": "new", "description": "N", "max_weight": 0.0, "disabled": 0},
		{"name": "new", "description": "N", "max_weight": 0.0, "disabled": 0},
	]
	inserts, updates, missing = directories.plan_sync(existing, incoming, fields, disable_missing=True)
	assert [r["name"] for r in inserts] == ["new"]
	assert updates == [("b", {"description": "B2", "disabled": 0})]
	assert missing == ["gone"]


def test_plan_sync_without_disabling():
	assert directories.plan_sync({"x": {"city_name": "X"}}, [], ("city_name",)) == ([], [], [])


def test_load_sender_with_one_counterparty():
	assert directories.load_sender(Client(FAKE_KEY, transport=transport())) == {
		"sender_ref": "00000000-0000-4000-8000-000000000301",
		"sender_name": "ФОП Вигаданий Іван",
		"contact_ref": "00000000-0000-4000-8000-000000000311",
		"contact_name": "Вигаданий Іван",
		"sender_phone": "380000000001",
		"sender_address_ref": "00000000-0000-4000-8000-000000000321",
		"sender_address": "вул. Вигадана, 1",
	}


def test_load_sender_with_several_asks_for_a_choice_then_loads_it():
	t = transport(**{"Counterparty.getCounterparties": fixture("counterparty_getCounterparties_two")})
	c = Client(FAKE_KEY, transport=t)
	assert directories.load_sender(c) == {
		"choices": [
			{"ref": "00000000-0000-4000-8000-000000000301", "name": "ФОП Вигаданий Іван"},
			{"ref": "00000000-0000-4000-8000-000000000302", "name": "ТОВ Казка"},
		]
	}
	assert directories.load_sender(c, "00000000-0000-4000-8000-000000000302")["sender_name"] == "ТОВ Казка"
	assert t.calls("Counterparty.getCounterpartyContactPersons")[-1]["Ref"].endswith("302")


def test_load_sender_refuses_a_foreign_choice_and_an_empty_answer():
	c = Client(FAKE_KEY, transport=transport())
	with pytest.raises(NovaPoshtaError):
		directories.load_sender(c, "not-mine")
	empty = transport(**{"Counterparty.getCounterparties": {"success": True, "data": []}})
	with pytest.raises(NovaPoshtaError):
		directories.load_sender(Client(FAKE_KEY, transport=empty))


def test_load_sender_without_contact_or_address():
	t = transport(
		**{
			"Counterparty.getCounterpartyContactPersons": {"success": True, "data": []},
			"Counterparty.getCounterpartyAddresses": {"success": True, "data": []},
		}
	)
	result = directories.load_sender(Client(FAKE_KEY, transport=t))
	assert result["contact_ref"] == "" and result["sender_address_ref"] == ""


def test_an_empty_answer_for_a_type_disables_nothing_of_that_type():
	rows = [{"branch_type": "Branch"}]
	assert directories.disable_scope(rows, include_parcel_lockers=True) == {"Branch"}
	assert directories.disable_scope([], include_parcel_lockers=False) == {"Parcel locker"}
	existing = {
		"b": {"branch_type": "Branch", "disabled": 0},
		"l": {"branch_type": "Parcel locker", "disabled": 0},
	}
	_, _, missing = directories.plan_sync(
		existing, [], ("branch_type", "disabled"), disable_missing=True, disable_types={"Branch"}
	)
	assert missing == ["b"]
