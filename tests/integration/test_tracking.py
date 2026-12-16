import frappe
import pytest

from foss_nova_poshta import shipment as np_shipment
from foss_nova_poshta import tracking as np_tracking
from foss_nova_poshta.setup.fields import NOTIFICATION
from tests.integration import world
from tests.integration.test_waybill import ready  # noqa: F401 - the fixture of a site ready for waybills


def answer(code, text, number="20400000000001", **extra):
	return {"success": True, "data": [{"Number": number, "StatusCode": code, "Status": text, **extra}]}


def booked(ready_fixture):
	transport, _ = ready_fixture
	order = world.sales_order()
	note = world.delivery_note(order)
	ship = world.shipment(note)
	np_shipment.create_waybill(ship.name)
	return transport, order, note, frappe.get_doc("Shipment", ship.name)


def test_the_hourly_job_writes_the_status_everywhere(ready):  # noqa: F811
	transport, order, note, ship = booked(ready)
	transport.answers["TrackingDocument.getStatusDocuments"] = answer("7", "Прибув у відділення")
	np_tracking.track_shipments()
	ship.reload()
	assert (ship.tracking_status, ship.status, ship.np_status_code) == ("In Progress", "Booked", "7")
	assert ship.tracking_status_info == "Прибув у відділення" and ship.np_last_checked
	assert frappe.db.get_value("Delivery Note", note.name, "np_status") == "Прибув у відділення"
	assert frappe.db.get_value("Sales Order", order.name, "np_status") == "Прибув у відділення"
	(call,) = transport.calls("TrackingDocument.getStatusDocuments")
	assert {"DocumentNumber": "20400000000001", "Phone": "380000000001"} in call["Documents"]

	transport.answers["TrackingDocument.getStatusDocuments"] = answer("9", "Відправлення отримано")
	np_tracking.track_shipments()
	ship.reload()
	assert (ship.tracking_status, ship.status) == ("Delivered", "Completed")
	count = len(transport.calls("TrackingDocument.getStatusDocuments"))
	np_tracking.track_shipments()
	later = transport.calls("TrackingDocument.getStatusDocuments")[count:]
	assert all(
		d["DocumentNumber"] != ship.awb_number for c in later for d in c["Documents"]
	)  # final: no longer asked


def test_a_refused_parcel_is_returned(ready):  # noqa: F811
	transport, _, _, ship = booked(ready)
	transport.answers["TrackingDocument.getStatusDocuments"] = answer("103", "Відмова одержувача")
	np_tracking.update_status(ship.name)
	ship.reload()
	assert (ship.tracking_status, ship.status) == ("Returned", "Completed")


def test_a_waybill_deleted_at_the_carrier_is_cleared(ready):  # noqa: F811
	transport, _, note, ship = booked(ready)
	transport.answers["TrackingDocument.getStatusDocuments"] = answer("2", "Видалено")
	np_tracking.track_shipments()
	ship.reload()
	assert not ship.awb_number and ship.status == "Submitted"
	assert not frappe.db.get_value("Delivery Note", note.name, "np_waybill_number")


def test_nothing_is_tracked_while_switched_off(ready):  # noqa: F811
	transport, _, _, _ = booked(ready)
	frappe.db.set_single_value("Nova Poshta Settings", "enabled", 0)
	np_tracking.track_shipments()
	assert transport.calls("TrackingDocument.getStatusDocuments") == []


def test_the_tracking_mail_exists_switched_off_and_fires_when_on(ready, monkeypatch):  # noqa: F811
	from frappe.email.doctype.notification.notification import Notification

	notification = frappe.get_doc("Notification", NOTIFICATION)
	assert notification.enabled == 0 and notification.value_changed == "awb_number"
	assert frappe.db.exists("Email Template", "Nova Poshta tracking number (en)")
	sent = []
	monkeypatch.setattr(Notification, "send", lambda self, doc: sent.append((self.name, doc.awb_number)))
	booked(ready)
	assert sent == []  # switched off
	notification.enabled = 1
	notification.save()
	frappe.cache.hdel("notifications", "Shipment")
	booked(ready)
	assert sent == [(NOTIFICATION, "20400000000001")]


def test_a_user_without_the_right_cannot_update(ready):  # noqa: F811
	from tests.integration.conftest import make_user

	_, _, _, ship = booked(ready)
	frappe.set_user(make_user("np-stock-user@example.com", ["Stock User"]))
	with pytest.raises(frappe.PermissionError):
		np_tracking.update_status(ship.name)
