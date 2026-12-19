"""The custom fields of the app, as plain data (no Frappe import), so that unit tests can check the copy rules."""

SERVICE_OPTIONS = "\nTo branch\nTo parcel locker\nTo the door"


def _input_fields(insert_after, allow_on_submit=0):
	"""The delivery fields the manager fills; they are copied by the standard mappers (never `no_copy`)."""
	aos = {"allow_on_submit": 1} if allow_on_submit else {}
	return [
		{
			"fieldname": "np_section",
			"fieldtype": "Section Break",
			"label": "Nova Poshta",
			"insert_after": insert_after,
			"collapsible": 0,
		},
		{
			"fieldname": "np_service_type",
			"fieldtype": "Select",
			"label": "Delivery",
			"options": SERVICE_OPTIONS,
			"insert_after": "np_section",
			"description": "Where Nova Poshta delivers: a branch, a parcel locker or the recipient's door.",
			**aos,
		},
		{
			"fieldname": "np_city",
			"fieldtype": "Link",
			"label": "City",
			"options": "Nova Poshta City",
			"insert_after": "np_service_type",
			"description": "The recipient's city, from the Nova Poshta directory.",
			**aos,
		},
		{
			"fieldname": "np_branch",
			"fieldtype": "Link",
			"label": "Branch or parcel locker",
			"options": "Nova Poshta Branch",
			"insert_after": "np_city",
			"description": "A branch or parcel locker of the chosen city.",
			"depends_on": "eval:doc.np_service_type && doc.np_service_type != 'To the door'",
			**aos,
		},
		{
			"fieldname": "np_street",
			"fieldtype": "Data",
			"label": "Street",
			"insert_after": "np_branch",
			"description": "The recipient's street, for delivery to the door.",
			"depends_on": "eval:doc.np_service_type == 'To the door'",
			**aos,
		},
		{
			"fieldname": "np_house",
			"fieldtype": "Data",
			"label": "House",
			"insert_after": "np_street",
			"description": "The house number.",
			"depends_on": "eval:doc.np_service_type == 'To the door'",
			**aos,
		},
		{
			"fieldname": "np_flat",
			"fieldtype": "Data",
			"label": "Flat",
			"insert_after": "np_house",
			"description": "The flat number, if any.",
			"depends_on": "eval:doc.np_service_type == 'To the door'",
			**aos,
		},
		{"fieldname": "np_column", "fieldtype": "Column Break", "insert_after": "np_flat"},
		{
			"fieldname": "np_recipient_name",
			"fieldtype": "Data",
			"label": "Recipient",
			"insert_after": "np_column",
			"description": "Surname and first name in Ukrainian letters.",
			**aos,
		},
		{
			"fieldname": "np_recipient_phone",
			"fieldtype": "Data",
			"label": "Recipient phone",
			"insert_after": "np_recipient_name",
			"description": "The recipient's mobile phone.",
			**aos,
		},
		{
			"fieldname": "np_cod",
			"fieldtype": "Check",
			"label": "Cash on delivery",
			"default": "1",
			"insert_after": "np_recipient_phone",
			"description": "The recipient pays for the goods on receipt; Nova Poshta sends you the money as a transfer.",
			**aos,
		},
		{
			"fieldname": "np_payment_control",
			"fieldtype": "Check",
			"label": "Payment control",
			"insert_after": "np_cod",
			"description": "The recipient pays for the goods on receipt; Nova Poshta pays the money to your bank account. Use this or cash on delivery.",
			**aos,
		},
	]


def _result(fieldname, label, fieldtype="Data", insert_after=None, **extra):
	"""A field the app writes: read-only, never copied, written on submitted documents with `db_set`."""
	field = {
		"fieldname": fieldname,
		"fieldtype": fieldtype,
		"label": label,
		"read_only": 1,
		"no_copy": 1,
		"allow_on_submit": 1,
		**extra,
	}
	if insert_after:
		field["insert_after"] = insert_after
	return field


INPUT_FIELDNAMES = (
	"np_service_type",
	"np_city",
	"np_branch",
	"np_street",
	"np_house",
	"np_flat",
	"np_recipient_name",
	"np_recipient_phone",
	"np_cod",
	"np_payment_control",
)


def custom_fields():
	sales_order = _input_fields("named_place") + [
		_result(
			"np_waybill_number", "Waybill number", insert_after="np_payment_control", in_standard_filter=1
		),
		_result("np_status", "Delivery status", insert_after="np_waybill_number"),
	]
	shipment = _input_fields("shipment_delivery_note", allow_on_submit=1) + [
		{
			"fieldname": "np_payer",
			"fieldtype": "Select",
			"label": "Delivery paid by",
			"options": "Recipient\nSender",
			"default": "Recipient",
			"insert_after": "np_payment_control",
			"description": "Who pays Nova Poshta for the delivery.",
			"allow_on_submit": 1,
		},
		{
			"fieldname": "np_payment_method",
			"fieldtype": "Select",
			"label": "Payment method",
			"options": "Cash\nNon-cash",
			"default": "Cash",
			"insert_after": "np_payer",
			"description": "How the delivery is paid to Nova Poshta.",
			"allow_on_submit": 1,
		},
		{
			"fieldname": "np_cod_amount",
			"fieldtype": "Currency",
			"label": "Amount to collect",
			"insert_after": "np_payment_method",
			"allow_on_submit": 1,
			"description": "The delivery notes minus the advance paid on their sales orders, in the company currency.",
		},
		_result("np_status_code", "Nova Poshta status code", insert_after="np_cod_amount"),
		_result("np_last_checked", "Status checked at", "Datetime", insert_after="np_status_code"),
		_result(
			"np_registry_number", "Registry number", insert_after="np_last_checked", in_standard_filter=1
		),
		_result("np_registry_ref", "Registry reference", insert_after="np_registry_number", hidden=1),
		_result("np_return_number", "Return number", insert_after="np_registry_ref"),
		_result("np_return_status", "Return status", insert_after="np_return_number"),
		_result("np_return_code", "Return status code", insert_after="np_return_status", hidden=1),
	]
	return {
		"Sales Order": sales_order,
		"Quotation": _input_fields("named_place"),
		"Shipping Rule": [
			{
				"fieldname": "np_delivery",
				"fieldtype": "Check",
				"label": "Nova Poshta delivery",
				"insert_after": "disabled",
				"description": "Orders with this rule are sent with Nova Poshta and ask for a city and a branch.",
			},
		],
		"Shipment": shipment,
		"Delivery Note": [
			_result("np_waybill_number", "Nova Poshta waybill", insert_after="lr_date", in_standard_filter=1),
			_result("np_status", "Nova Poshta status", insert_after="np_waybill_number"),
		],
		"Sales Invoice": [
			_result(
				"np_waybill_number",
				"Nova Poshta waybill",
				insert_after="named_place",
				in_standard_filter=1,
				in_list_view=1,
			),
			_result(
				"np_status",
				"Nova Poshta status",
				insert_after="np_waybill_number",
				in_standard_filter=1,
				in_list_view=1,
			),
		],
	}


NOTIFICATION = "Nova Poshta tracking number"
EMAIL_TEMPLATES = {
	"Nova Poshta tracking number (uk)": {
		"subject": "Ваше замовлення відправлено Новою Поштою",
		"response": (
			"<p>Добрий день!</p>"
			"<p>Ваше замовлення відправлено Новою Поштою. Номер накладної: <b>{{ doc.awb_number }}</b>.</p>"
			'<p>Відстежити посилку: <a href="{{ doc.tracking_url }}">{{ doc.tracking_url }}</a></p>'
			"<p>Дякуємо за замовлення!</p>"
		),
	},
	"Nova Poshta tracking number (en)": {
		"subject": "Your order has been sent with Nova Poshta",
		"response": (
			"<p>Hello,</p>"
			"<p>Your order has been sent with Nova Poshta. Tracking number: <b>{{ doc.awb_number }}</b>.</p>"
			'<p>Track the parcel: <a href="{{ doc.tracking_url }}">{{ doc.tracking_url }}</a></p>'
			"<p>Thank you for your order!</p>"
		),
	},
}


def notification():
	"""The tracking mail to the customer: off until the site owner switches it on in Notification."""
	template = EMAIL_TEMPLATES["Nova Poshta tracking number (uk)"]
	return {
		"doctype": "Notification",
		"name": NOTIFICATION,
		"subject": template["subject"],
		"document_type": "Shipment",
		"event": "Value Change",
		"value_changed": "awb_number",
		"condition": 'doc.service_provider == "Nova Poshta" and doc.awb_number',
		"channel": "Email",
		"enabled": 0,
		"is_standard": 0,
		"recipients": [{"receiver_by_document_field": "delivery_contact_email"}],
		"message_type": "HTML",
		"message": template["response"],
	}
