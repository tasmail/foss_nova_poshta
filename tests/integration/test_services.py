import frappe
import pytest

from foss_nova_poshta import actions
from foss_nova_poshta import tracking as np_tracking
from tests.fakes import fixture
from tests.integration.conftest import make_user
from tests.integration.test_tracking import answer, booked
from tests.integration.test_waybill import ready  # noqa: F401 - the fixture of a site ready for waybills


def test_a_registry_of_selected_shipments_and_its_pdf(ready):  # noqa: F811
	transport, _, _, ship = booked(ready)
	transport.answers["ScanSheet.insertDocuments"] = fixture("scansheet_insertDocuments")
	result = actions.add_to_registry(frappe.as_json([ship.name]))
	assert result == {"number": "105-00000001", "added": 1, "errors": []}
	ship.reload()
	assert ship.np_registry_number == "105-00000001"
	url = actions.print_registry(ship.name)
	assert url.startswith("/private/files/") and "printScanSheet" in ready[1][-1]
	with pytest.raises(frappe.ValidationError, match="already in registry"):
		actions.add_to_registry(frappe.as_json([ship.name]))


def test_the_estimate_writes_nothing(ready):  # noqa: F811
	transport, order, _, ship = booked(ready)
	transport.answers["InternetDocument.getDocumentPrice"] = fixture("internetdocument_getDocumentPrice")
	modified = frappe.db.get_value("Sales Order", order.name, "modified")
	frappe.db.set_value("Sales Order", order.name, "advance_paid", 300, update_modified=False)
	assert actions.estimate("Sales Order", order.name) == {"cost": 97.5, "cod_fee": 50.0}
	assert actions.estimate("Shipment", ship.name) == {"cost": 97.5, "cod_fee": 50.0}
	call = transport.calls("InternetDocument.getDocumentPrice")[0]
	assert call["CityRecipient"] == "00000000-0000-4000-8000-000000000102" and call["RedeliveryCalculate"]
	assert call["RedeliveryCalculate"]["Amount"] == "700"
	assert frappe.db.get_value("Sales Order", order.name, "modified") == modified
	frappe.set_user(make_user("np-nobody@example.com", ["Stock User"]))
	with pytest.raises(frappe.PermissionError):
		actions.estimate("Shipment", ship.name)


def test_a_return_of_a_delivered_parcel_is_ordered_and_tracked(ready):  # noqa: F811
	transport, _, _, ship = booked(ready)
	transport.answers["TrackingDocument.getStatusDocuments"] = answer("9", "Отримано")
	np_tracking.track_shipments()
	transport.answers["AdditionalService.CheckPossibilityCreateReturn"] = fixture(
		"additionalservice_CheckPossibilityCreateReturn"
	)
	transport.answers["AdditionalService.save"] = fixture("additionalservice_save")
	assert actions.create_return(ship.name) == {"number": "102-00000001"}
	transport.answers["TrackingDocument.getStatusDocuments"] = answer(
		"9", "Отримано", LastCreatedOnTheBasisNumber="20400000000004"
	)
	np_tracking.track_shipments()
	assert frappe.db.get_value("Shipment", ship.name, "np_return_number") == "20400000000004"
	transport.answers["TrackingDocument.getStatusDocuments"] = answer(
		"5", "Прямує до міста", number="20400000000004"
	)
	np_tracking.track_shipments()
	ship.reload()
	assert ship.np_return_status == "Прямує до міста" and ship.np_return_code == "5"
	assert ship.tracking_status == "Delivered"
	assert ship.name in [r.name for r in np_tracking.open_returns()]
	old = frappe.utils.add_days(frappe.utils.now_datetime(), -31)
	frappe.db.set_value("Shipment", ship.name, "modified", old, update_modified=False)
	assert ship.name not in [r.name for r in np_tracking.open_returns()]  # asked for 30 days only
	frappe.db.set_value("Shipment", ship.name, "modified", frappe.utils.now_datetime(), update_modified=False)
	transport.answers["TrackingDocument.getStatusDocuments"] = answer(
		"9", "Отримано", number="20400000000004"
	)
	np_tracking.track_shipments()
	assert ship.name not in [r.name for r in np_tracking.open_returns()]  # final: no longer asked


def test_a_refused_parcel_gets_its_return_number(ready):  # noqa: F811
	transport, _, _, ship = booked(ready)
	transport.answers["TrackingDocument.getStatusDocuments"] = answer(
		"103", "Відмова одержувача", LastCreatedOnTheBasisNumber="20400000000004"
	)
	np_tracking.track_shipments()
	ship.reload()
	assert ship.tracking_status == "Returned" and ship.np_return_number == "20400000000004"
	with pytest.raises(frappe.ValidationError, match="delivered"):
		actions.create_return(ship.name)
