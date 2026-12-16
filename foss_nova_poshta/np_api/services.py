"""The registry (scan sheet), the price estimate and the return order. No Frappe here."""

from foss_nova_poshta.np_api.client import NovaPoshtaError
from foss_nova_poshta.np_api.waybill import _fmt, _num

REGISTRY_PRINT_URL = "https://my.novaposhta.ua/scanSheet/printScanSheet/refs[]/{ref}/type/pdf/apiKey/{key}"
# The carrier's public reason of a return order: "refusal of delivery", subtype "does not fit the order".
RETURN_REASON = "49754eb2-a9e1-11e3-9fa0-0050568002cf"
RETURN_SUBTYPE = "49754ec8-a9e1-11e3-9fa0-0050568002cf"


def add_to_registry(client, waybill_refs, date):
	"""Put waybills into one new registry: `{"ref", "number", "added": [waybill refs], "errors": [texts]}`."""
	data = client.call("ScanSheet", "insertDocuments", {"DocumentRefs": list(waybill_refs), "Date": date})
	row = data[0] if data else {}
	inner = row.get("Data") if isinstance(row.get("Data"), dict) else {}
	failed = [*(row.get("Errors") or []), *(inner.get("Errors") or []), *(inner.get("Warnings") or [])]
	failed_refs = {e.get("Ref") for e in failed if isinstance(e, dict)}
	errors = [str(e.get("Error") or e.get("Warning") or e) if isinstance(e, dict) else str(e) for e in failed]
	if not row.get("Ref") or not row.get("Number"):
		raise NovaPoshtaError("Nova Poshta did not make the registry: " + ("; ".join(errors) or "no answer."))
	added = [ref for ref in waybill_refs if ref not in failed_refs]
	return {"ref": row["Ref"], "number": str(row["Number"]), "added": added, "errors": errors}


def registry_print_url(ref):
	"""The registry PDF address with a `{key}` placeholder that only `Client.pdf` fills, on the server."""
	if not ref or "/" in ref or "{" in ref:
		raise NovaPoshtaError("This shipment is not in a registry.")
	return REGISTRY_PRINT_URL.replace("{ref}", ref)


def estimate(
	client, *, city_sender, city_recipient, weight, seats, cost, service_type, cargo_type, cod_amount
):
	"""The carrier's cost of delivery and of the cash-on-delivery transfer: `{"cost", "cod_fee"}`."""
	if not (city_sender and city_recipient):
		raise NovaPoshtaError("Choose the sender city in the Nova Poshta account and the recipient's city.")
	properties = {
		"CitySender": city_sender,
		"CityRecipient": city_recipient,
		"Weight": _fmt(max(_num(weight), 0.1)),
		"ServiceType": service_type,
		"Cost": str(max(round(_num(cost)), 1)),
		"CargoType": cargo_type or "Parcel",
		"SeatsAmount": str(max(int(_num(seats)), 1)),
	}
	if _num(cod_amount) > 0:
		properties["RedeliveryCalculate"] = {"CargoType": "Money", "Amount": str(round(_num(cod_amount)))}
	data = client.call("InternetDocument", "getDocumentPrice", properties)
	if not data:
		raise NovaPoshtaError("Nova Poshta did not return a price.")
	return {"cost": _num(data[0].get("Cost")), "cod_fee": _num(data[0].get("CostRedelivery"))}


def create_return(client, number):
	"""Ask the carrier to bring a delivered parcel back to the sender's own address; returns the return order
	`{"number", "ref"}` (an order number such as `102-...`; the return waybill appears later in the tracking)."""
	possible = client.call("AdditionalService", "CheckPossibilityCreateReturn", {"Number": number})
	address = next((row.get("Ref") for row in possible if row.get("Ref")), None)
	if not address:
		raise NovaPoshtaError("Nova Poshta does not allow a return of this parcel.")
	data = client.call(
		"AdditionalService",
		"save",
		{
			"IntDocNumber": number,
			"PaymentMethod": "Cash",
			"OrderType": "orderCargoReturn",
			"Reason": RETURN_REASON,
			"SubtypeReason": RETURN_SUBTYPE,
			"ReturnAddressRef": address,
		},
	)
	row = next((r for r in data if r.get("Number")), None)
	if not row:
		raise NovaPoshtaError("Nova Poshta did not return the number of the return order.")
	return {"number": str(row["Number"]), "ref": row.get("Ref") or ""}
