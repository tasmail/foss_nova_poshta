"""The waybill: checks of the recipient, seats, cash on delivery and payment control, and the `InternetDocument.save`
payload. No Frappe here; every input is a plain value or dict."""

import re

from foss_nova_poshta.np_api.client import NovaPoshtaError

TO_BRANCH = "To branch"
TO_LOCKER = "To parcel locker"
TO_DOOR = "To the door"
SERVICE_TYPES = (TO_BRANCH, TO_LOCKER, TO_DOOR)
AT_BRANCH = "At a branch"
FROM_ADDRESS = "From the address"
PAYMENT_METHODS = {"Cash": "Cash", "Non-cash": "NonCash"}

TRACKING_URL = "https://novaposhta.ua/tracking/?cargo_number={number}"
PRINT_URLS = {
	"waybill": "https://my.novaposhta.ua/orders/printDocument/orders[]/{number}/type/pdf/apiKey/{key}",
	"sticker": "https://my.novaposhta.ua/orders/printMarking100x100/orders[]/{number}/type/pdf/apiKey/{key}",
}

_CYRILLIC_WORD = re.compile(r"^[А-ЩЬЮЯҐЄІЇа-щьюяґєії][А-ЩЬЮЯҐЄІЇа-щьюяґєії'’ʼ-]*$")


def check_recipient_name(name):
	"""At least two words, Cyrillic only; returns the name with single spaces."""
	words = (name or "").split()
	if len(words) < 2 or not all(_CYRILLIC_WORD.match(word) for word in words):
		raise NovaPoshtaError(
			"Enter the recipient's last and first name in Ukrainian letters (at least two words)."
		)
	return " ".join(words)


def normalize_phone(phone):
	"""A Ukrainian mobile number as 380XXXXXXXXX; refuses anything else."""
	digits = re.sub(r"\D", "", phone or "")
	if len(digits) == 10 and digits.startswith("0"):
		digits = "38" + digits
	if not re.fullmatch(r"380\d{9}", digits):
		raise NovaPoshtaError("Enter the recipient's phone as a Ukrainian number, for example 0501234567.")
	return digits


def _num(value):
	try:
		return float(value or 0)
	except (TypeError, ValueError):
		return 0.0


def _fmt(value):
	text = f"{float(value):.4f}".rstrip("0").rstrip(".")
	return text or "0"


def seats(parcels, box):
	"""One seat per parcel and per its count; a parcel without its size takes the size of the default box.

	The volumetric volume is width x length x height / 1,000,000 (cm to m3)."""
	out = []
	for parcel in parcels:
		width, length, height = (_num(parcel.get(k)) for k in ("width", "length", "height"))
		if not (width > 0 and length > 0 and height > 0):
			width, length, height = (_num(box.get(k)) for k in ("width", "length", "height"))
		weight = _num(parcel.get("weight")) or _num(box.get("weight"))
		if weight <= 0:
			raise NovaPoshtaError("Every parcel needs a weight.")
		for _ in range(max(int(_num(parcel.get("count")) or 1), 1)):
			out.append(
				{
					"volumetricVolume": _fmt(width * length * height / 1_000_000),
					"volumetricWidth": _fmt(width),
					"volumetricLength": _fmt(length),
					"volumetricHeight": _fmt(height),
					"weight": _fmt(weight),
				}
			)
	if not out:
		raise NovaPoshtaError("Add at least one parcel.")
	return out


def cod_amount(notes, advances):
	"""Cash on delivery: the sum of the delivery notes minus the advance paid on their sales orders, the advance of a
	sales order subtracted once however many of its notes are in the shipment.

	`notes` is a list of `(grand_total, sales_order or None)`, `advances` maps a sales order to its paid advance."""
	total = sum(_num(amount) for amount, _ in notes)
	orders = {order for _, order in notes if order}
	return round(total - sum(_num(advances.get(order)) for order in orders), 2)


def service_type(sender_pickup, recipient_service):
	sender = "Doors" if sender_pickup == FROM_ADDRESS else "Warehouse"
	recipient = "Doors" if recipient_service == TO_DOOR else "Warehouse"
	return sender + recipient


def build_save(sender, recipient, shipment):
	"""The method properties of `InternetDocument.save` (a private-person recipient given by city name, NewAddress=1).

	`sender`: city_ref, sender_ref, contact_ref, phone, pickup, branch_ref, address_ref.
	`recipient`: service_type, city_name, area, branch_number, street, house, flat, name, phone.
	`shipment`: payer, payment_method, cargo_type, description, cost, date (dd.mm.yyyy), parcels, box, cod,
	payment_control, cod_amount.
	"""
	if recipient.get("service_type") not in SERVICE_TYPES:
		raise NovaPoshtaError("Choose how the parcel is delivered: to a branch, a parcel locker or the door.")
	if not recipient.get("city_name"):
		raise NovaPoshtaError("Choose the recipient's city.")
	door = recipient["service_type"] == TO_DOOR
	if door and not (recipient.get("street") and recipient.get("house")):
		raise NovaPoshtaError("Enter the street and the house of the recipient.")
	if not door and not recipient.get("branch_number"):
		raise NovaPoshtaError("Choose the recipient's branch or parcel locker.")
	if not (sender.get("sender_ref") and sender.get("contact_ref") and sender.get("city_ref")):
		raise NovaPoshtaError("Load the sender and choose the sender city in the Nova Poshta account.")
	sender_address = (
		sender.get("address_ref") if sender.get("pickup") == FROM_ADDRESS else sender.get("branch_ref")
	)
	if not sender_address:
		raise NovaPoshtaError(
			"Choose the sender branch or load the sender address in the Nova Poshta account."
		)
	if shipment.get("cod") and shipment.get("payment_control"):
		raise NovaPoshtaError("Choose either cash on delivery or payment control, not both.")

	seat_list = seats(shipment.get("parcels") or [], shipment.get("box") or {})
	cost = round(_num(shipment.get("cost")))
	if cost <= 0:
		raise NovaPoshtaError("The declared value must be greater than 0.")
	properties = {
		"NewAddress": "1",
		"PayerType": shipment.get("payer") or "Recipient",
		"PaymentMethod": PAYMENT_METHODS.get(shipment.get("payment_method"), "Cash"),
		"DateTime": shipment["date"],
		"CargoType": shipment.get("cargo_type") or "Parcel",
		"ServiceType": service_type(sender.get("pickup"), recipient["service_type"]),
		"SeatsAmount": str(len(seat_list)),
		"Weight": _fmt(sum(_num(s["weight"]) for s in seat_list)),
		"VolumeGeneral": _fmt(sum(_num(s["volumetricVolume"]) for s in seat_list)),
		"OptionsSeat": seat_list,
		"Description": (shipment.get("description") or "").strip() or "Товари",
		"Cost": str(cost),
		"CitySender": sender["city_ref"],
		"Sender": sender["sender_ref"],
		"SenderAddress": sender_address,
		"ContactSender": sender["contact_ref"],
		"SendersPhone": normalize_phone(sender.get("phone")),
		"RecipientCityName": recipient["city_name"],
		"RecipientArea": recipient.get("area") or "",
		"RecipientAreaRegions": "",
		"RecipientAddressName": recipient["street"] if door else str(recipient["branch_number"]),
		"RecipientHouse": (recipient.get("house") or "") if door else "",
		"RecipientFlat": (recipient.get("flat") or "") if door else "",
		"RecipientName": check_recipient_name(recipient.get("name")),
		"RecipientType": "PrivatePerson",
		"RecipientsPhone": normalize_phone(recipient.get("phone")),
	}
	amount = round(_num(shipment.get("cod_amount")))
	if shipment.get("cod") and amount > 0:
		properties["BackwardDeliveryData"] = [
			{"PayerType": "Recipient", "CargoType": "Money", "RedeliveryString": str(amount)}
		]
	if shipment.get("payment_control"):
		if amount <= 0:
			raise NovaPoshtaError("Payment control needs an amount to collect greater than 0.")
		properties["AfterpaymentOnGoodsCost"] = str(amount)
	return properties


def parse_saved(data):
	"""The waybill of a `save` answer: `{"ref", "number", "cost"}`."""
	row = next((r for r in data if r.get("Ref") and r.get("IntDocNumber")), None)
	if not row:
		raise NovaPoshtaError(
			"Nova Poshta did not return the waybill number. Check the waybills in your Nova Poshta account."
		)
	return {"ref": row["Ref"], "number": str(row["IntDocNumber"]), "cost": _num(row.get("CostOnSite"))}


def tracking_url(number):
	return TRACKING_URL.format(number=number)


def print_url(kind, number):
	"""The carrier's PDF address with a `{key}` placeholder that only `Client.pdf` fills, on the server: the address
	with the key is never shown to the browser."""
	if not re.fullmatch(r"[0-9A-Za-z-]+", str(number or "")):
		raise NovaPoshtaError("This shipment has no waybill number.")
	return PRINT_URLS[kind].replace("{number}", str(number))


def check_branch(service, branch):
	"""The chosen branch fits the delivery: `branch` is `{"branch_type", "city", "disabled"}` or None, `service` is
	`{"service_type", "city"}`."""
	if service.get("service_type") == TO_DOOR or not service.get("service_type"):
		return
	if not branch:
		raise NovaPoshtaError("Choose the recipient's branch or parcel locker.")
	if branch.get("city") != service.get("city"):
		raise NovaPoshtaError("The branch is not in the chosen city.")
	if branch.get("disabled"):
		raise NovaPoshtaError("This branch is closed. Choose another one.")
	locker = branch.get("branch_type") == "Parcel locker"
	if locker != (service["service_type"] == TO_LOCKER):
		raise NovaPoshtaError(
			"The branch type does not match the delivery: choose a branch or a parcel locker."
		)
