"""Tracking: the status table and the batched `TrackingDocument.getStatusDocuments` call. No Frappe here."""

BATCH = 100  # the carrier refuses more than 100 documents in one call

IN_PROGRESS = "In Progress"
DELIVERED = "Delivered"
RETURNED = "Returned"

_ON_THE_WAY = {"1", "4", "41", "5", "6", "7", "8", "12", "101", "104", "111", "112"}
_DELIVERED = {"9", "10", "11", "106"}
_RETURNED = {"102", "103", "105", "108"}
DELETED = "2"
NOT_FOUND = "3"


def outcome(code):
	"""What a status code means for the Shipment: `{"tracking_status", "status", "final"}`, or `None` for "leave the
	status as it is" (not found). A deleted waybill (code 2) is `{"deleted": True}`; an unknown code is on the way."""
	code = str(code or "").strip()
	if code == DELETED:
		return {"deleted": True, "final": True}
	if code == NOT_FOUND:
		return None
	if code in _DELIVERED:
		return {"tracking_status": DELIVERED, "status": "Completed", "final": True}
	if code in _RETURNED:
		return {"tracking_status": RETURNED, "status": "Completed", "final": True}
	return {"tracking_status": IN_PROGRESS, "status": "Booked", "final": False}


def batches(items, size=BATCH):
	items = list(items)
	for start in range(0, len(items), size):
		yield items[start : start + size]


def track(client, numbers, phone=""):
	"""The carrier's status of every number, as `{number: {"code", "text", "return_number"}}`, 100 numbers per call.

	The sender's phone makes the carrier return the full answer (with the number of a return waybill)."""
	result = {}
	for batch in batches(numbers):
		rows = client.call(
			"TrackingDocument",
			"getStatusDocuments",
			{"Documents": [{"DocumentNumber": number, "Phone": phone or ""} for number in batch]},
		)
		for row in rows:
			number = str(row.get("Number") or "")
			if number:
				result[number] = {
					"code": str(row.get("StatusCode") or ""),
					"text": str(row.get("Status") or ""),
					"return_number": _return_number(row),
				}
	return result


def _return_number(row):
	"""The waybill the carrier made from this one (a return), if any; an order number with a dash is not a waybill."""
	number = str(row.get("LastCreatedOnTheBasisNumber") or "")
	return number if number.isdigit() else ""
