"""The shop cart's Nova Poshta block: what the buyer may write, checked before it touches the cart. No Frappe here."""

from foss_nova_poshta.np_api.client import NovaPoshtaError
from foss_nova_poshta.np_api.waybill import TO_DOOR, check_branch, check_recipient_name, normalize_phone

# Every text of the cart script (`public/js/np_cart.js`): a website page does not carry the app's translations, so
# `get_delivery` sends them translated with the block.
CART_TEXTS = (
	"Nova Poshta delivery",
	"Delivery type",
	"To branch",
	"To parcel locker",
	"To the door",
	"City",
	"Branch",
	"Branch number",
	"Street",
	"House",
	"Flat",
	"Recipient",
	"Recipient phone",
	"Save delivery",
	"Nova Poshta's own delivery cost for this order is about {0} UAH; it is paid as the delivery terms say.",
)
MIN_QUERY = 2
MAX_ROWS = 20
WRITABLE = (
	"np_service_type",
	"np_city",
	"np_branch",
	"np_street",
	"np_house",
	"np_flat",
	"np_recipient_name",
	"np_recipient_phone",
)


def clean_values(values):
	"""Only the writable delivery fields, as short stripped strings; anything else the browser sends is dropped."""
	return {field: str(values.get(field) or "").strip()[:140] for field in WRITABLE}


def check_values(values, branch):
	"""The block is complete and consistent: the branch (`{"branch_type", "city", "disabled"}` or None) belongs to the
	city and fits the delivery; a door delivery has a street and a house. A recipient's name and phone, when given, are
	the ones a waybill accepts (the phone is stored as 380XXXXXXXXX)."""
	if not values.get("np_service_type") or not values.get("np_city"):
		raise NovaPoshtaError("Choose how and where Nova Poshta delivers the order.")
	if values.get("np_recipient_name"):
		values["np_recipient_name"] = check_recipient_name(values["np_recipient_name"])
	if values.get("np_recipient_phone"):
		values["np_recipient_phone"] = normalize_phone(values["np_recipient_phone"])
	if values["np_service_type"] == TO_DOOR:
		if not (values.get("np_street") and values.get("np_house")):
			raise NovaPoshtaError("Enter the street and the house of the recipient.")
		return
	check_branch({"service_type": values["np_service_type"], "city": values["np_city"]}, branch)


def is_complete(values):
	"""Whether a cart's block allows the order to be placed (the server-side gate of the checkout)."""
	if not values.get("np_service_type") or not values.get("np_city"):
		return False
	if values["np_service_type"] == TO_DOOR:
		return bool(values.get("np_street") and values.get("np_house"))
	return bool(values.get("np_branch"))


def query_text(text):
	text = (text or "").strip()
	return text if len(text) >= MIN_QUERY else ""


def estimate_cache_key(city_sender, city_recipient, weight, service_type, amount):
	"""One cached estimate per city pair, weight, delivery and amount (the transfer fee depends on the amount)."""
	weight, amount = round(float(weight or 0), 1), round(float(amount or 0))
	return f"foss_nova_poshta:estimate:{city_sender}:{city_recipient}:{weight}:{service_type}:{amount}"
