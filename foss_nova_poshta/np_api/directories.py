"""The carrier's directories (cities and branches) and the sender data, as plain rows; no Frappe here."""

from foss_nova_poshta.np_api.client import NovaPoshtaError

# The three branch types the app offers, by the carrier's type reference (kept as a table: no extra type call).
BRANCH = "Branch"
CARGO_BRANCH = "Cargo branch"
PARCEL_LOCKER = "Parcel locker"
BRANCH_TYPES = {
	"841339c7-591a-42e2-8233-7a0a00f0ed6f": BRANCH,
	"9a68df70-0267-42a8-bb5c-37f427e36ee4": CARGO_BRANCH,
	"f9316480-5f2d-425d-bc2c-ac7cd29decf0": PARCEL_LOCKER,
}
PAGE_SIZE = 500

CITY_FIELDS = ("city_name", "area", "settlement_type", "city_id")
BRANCH_FIELDS = ("description", "number", "branch_type", "city", "max_weight", "disabled")


def _text(value):
	return str(value).strip() if value is not None else ""


def _number(value):
	try:
		return float(value or 0)
	except (TypeError, ValueError):
		return 0.0


def city_rows(client):
	"""Every city of the carrier as `{"name": Ref, ...CITY_FIELDS}`."""
	for row in client.pages("Address", "getCities", limit=PAGE_SIZE):
		if not row.get("Ref"):
			continue
		yield {
			"name": row["Ref"],
			"city_name": _text(row.get("Description")),
			"area": _text(row.get("AreaDescription")),
			"settlement_type": _text(row.get("SettlementTypeDescription")),
			"city_id": _text(row.get("CityID")),
		}


def branch_types(include_parcel_lockers):
	return [ref for ref, kind in BRANCH_TYPES.items() if include_parcel_lockers or kind != PARCEL_LOCKER]


def branch_rows(client, include_parcel_lockers=True):
	"""Every branch of the offered types as `{"name": Ref, ...BRANCH_FIELDS}`, one paged call per type."""
	for type_ref in branch_types(include_parcel_lockers):
		for row in client.pages(
			"Address", "getWarehouses", {"TypeOfWarehouseRef": type_ref, "Language": "UA"}, limit=PAGE_SIZE
		):
			if not row.get("Ref") or not row.get("CityRef"):
				continue
			yield {
				"name": row["Ref"],
				"description": _text(row.get("Description")),
				"number": _text(row.get("Number")),
				"branch_type": BRANCH_TYPES[type_ref],
				"city": row["CityRef"],
				"max_weight": _number(row.get("TotalMaxWeightAllowed") or row.get("PlaceMaxWeightAllowed")),
				"disabled": 0,
			}


def disable_scope(rows, include_parcel_lockers):
	"""The branch types whose stored branches may be disabled when missing: the types the carrier answered with at least
	one row (an empty answer for a type is not taken as "every branch closed"), and the parcel lockers when they are no
	longer offered."""
	scope = {row["branch_type"] for row in rows}
	if not include_parcel_lockers:
		scope.add(PARCEL_LOCKER)
	return scope


def plan_sync(existing, incoming, fields, *, disable_missing=False, disable_types=None):
	"""What to write so that the stored rows match the answer.

	`existing` maps a name to a dict of `fields` as stored; `incoming` is an iterable of rows with "name" and `fields`.
	Returns `(inserts, updates, missing)`: rows to insert, `(name, changed fields)` pairs to update, and with
	`disable_missing` the names that are stored, not yet disabled, and gone from the answer (never deleted: old documents
	link to them); with `disable_types`, only stored rows of those `branch_type`s are disabled.
	"""
	inserts, updates, seen = [], [], set()
	for row in incoming:
		name = row["name"]
		if name in seen:
			continue
		seen.add(name)
		stored = existing.get(name)
		if stored is None:
			inserts.append(row)
			continue
		changed = {f: row[f] for f in fields if not _same(stored.get(f), row[f])}
		if changed:
			updates.append((name, changed))
	missing = []
	if disable_missing:
		missing = sorted(
			name
			for name, stored in existing.items()
			if name not in seen
			and not stored.get("disabled")
			and (disable_types is None or stored.get("branch_type") in disable_types)
		)
	return inserts, updates, missing


def _same(stored, new):
	if isinstance(new, float):
		return abs(_number(stored) - new) < 1e-9
	if isinstance(new, int):
		return int(stored or 0) == new
	return (stored or "") == (new or "")


def sender_choices(client):
	"""The sender counterparties of the key, as `[{"ref", "name"}]`."""
	rows = client.call("Counterparty", "getCounterparties", {"CounterpartyProperty": "Sender", "Page": "1"})
	return [{"ref": r["Ref"], "name": _text(r.get("Description"))} for r in rows if r.get("Ref")]


def load_sender(client, counterparty_ref=None):
	"""The sender of the key: its counterparty, first contact person and first address.

	With several counterparties and none chosen, returns `{"choices": [...]}` so that the user picks one.
	"""
	choices = sender_choices(client)
	if not choices:
		raise NovaPoshtaError("No sender was found for this key in Nova Poshta.")
	if counterparty_ref:
		chosen = [c for c in choices if c["ref"] == counterparty_ref]
		if not chosen:
			raise NovaPoshtaError("The chosen sender does not belong to this key.")
	elif len(choices) > 1:
		return {"choices": choices}
	else:
		chosen = choices
	sender = chosen[0]
	contacts = client.call(
		"Counterparty", "getCounterpartyContactPersons", {"Ref": sender["ref"], "Page": "1"}
	)
	contact = next((c for c in contacts if c.get("Ref")), {})
	addresses = client.call(
		"Counterparty", "getCounterpartyAddresses", {"Ref": sender["ref"], "CounterpartyProperty": "Sender"}
	)
	address = next((a for a in addresses if a.get("Ref")), {})
	return {
		"sender_ref": sender["ref"],
		"sender_name": sender["name"],
		"contact_ref": contact.get("Ref", ""),
		"contact_name": _text(contact.get("Description")),
		"sender_phone": _text(contact.get("Phones")),
		"sender_address_ref": address.get("Ref", ""),
		"sender_address": _text(address.get("Description")),
	}
