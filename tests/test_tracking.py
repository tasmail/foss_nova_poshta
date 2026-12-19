import pytest

from foss_nova_poshta.np_api import tracking
from foss_nova_poshta.np_api.client import Client
from tests.fakes import FAKE_KEY, FakeTransport, fixture


@pytest.mark.parametrize(
	"code", ["1", "4", "41", "5", "6", "7", "8", "12", "101", "104", "111", "112", "999", ""]
)
def test_on_the_way_and_unknown_codes(code):
	assert tracking.outcome(code) == {"tracking_status": "In Progress", "status": "Booked", "final": False}


@pytest.mark.parametrize("code", ["9", "10", "11", "106", 9])
def test_received(code):
	assert tracking.outcome(code) == {"tracking_status": "Delivered", "status": "Completed", "final": True}


@pytest.mark.parametrize("code", ["102", "103", "105", "108"])
def test_returned(code):
	assert tracking.outcome(code) == {"tracking_status": "Returned", "status": "Completed", "final": True}


def test_deleted_and_not_found():
	assert tracking.outcome("2") == {"deleted": True, "final": True}
	assert tracking.outcome("3") is None


def test_lost_is_never_set():
	codes = [str(c) for c in range(200)]
	assert all((tracking.outcome(c) or {}).get("tracking_status") != "Lost" for c in codes)


def test_batches_of_100():
	assert [len(b) for b in tracking.batches(range(250))] == [100, 100, 50]


def test_track_sends_100_numbers_per_call_with_the_sender_phone():
	transport = FakeTransport(
		{"TrackingDocument.getStatusDocuments": fixture("trackingdocument_getStatusDocuments")}
	)
	numbers = [f"2040000000{i:04d}" for i in range(150)]
	states = tracking.track(Client(FAKE_KEY, transport=transport), numbers, "380000000001")
	calls = transport.calls("TrackingDocument.getStatusDocuments")
	assert [len(c["Documents"]) for c in calls] == [100, 50]
	assert calls[0]["Documents"][0] == {"DocumentNumber": "20400000000000", "Phone": "380000000001"}
	assert states["20400000000001"] == {"code": "7", "text": "Прибув у відділення", "return_number": ""}
	assert states["20400000000003"]["return_number"] == "20400000000004"


def test_an_order_number_is_not_a_return_waybill():
	assert tracking._return_number({"LastCreatedOnTheBasisNumber": "102-00000001"}) == ""
	transport = FakeTransport(
		{"TrackingDocument.getStatusDocuments": {"success": True, "data": [{"Status": "x"}]}}
	)
	assert tracking.track(Client(FAKE_KEY, transport=transport), ["1"]) == {}


def test_the_delivery_problems_report_lists_returns_and_the_failed_attempt():
	import json
	from pathlib import Path

	import foss_nova_poshta

	path = (
		Path(foss_nova_poshta.__file__).parent / "nova_poshta/report/delivery_problems/delivery_problems.json"
	)
	report = json.loads(path.read_text(encoding="utf-8"))
	assert report["ref_doctype"] == "Shipment" and report["report_type"] == "Report Builder"
	((doctype, field, op, codes, _),) = json.loads(report["json"])["filters"]
	assert (doctype, field, op) == ("Shipment", "np_status_code", "in")
	assert set(codes) == tracking._RETURNED | {"111"}
