"""Orders, delivery notes and shipments for the integration tests (fictional data; names start with `NP Test`)."""

import frappe
from frappe.utils import add_days, nowdate

from tests.integration.conftest import COMPANY

CUSTOMER = "NP Test Customer"
ITEM = "NP Test Item"
RULE = "NP Test Rule"
PRICE_LIST = "NP Test Selling"
CITY_B = "00000000-0000-4000-8000-000000000102"
BRANCH_B = "00000000-0000-4000-8000-000000000202"
CITY_A = "00000000-0000-4000-8000-000000000101"
BRANCH_A = "00000000-0000-4000-8000-000000000201"
ORDER_FIELDS = {
	"np_service_type": "To branch",
	"np_city": CITY_B,
	"np_branch": BRANCH_B,
	"np_recipient_name": "Вигаданенко Петро",
	"np_recipient_phone": "380000000002",
	"np_cod": 1,
	"np_payment_control": 0,
}


def _address(title, links, **extra):
	name = frappe.db.get_value("Address", {"address_title": title})
	if name:
		return name
	doc = frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": title,
			"address_type": "Shipping",
			"address_line1": "вул. Вигадана, 1",
			"city": "Вигадане",
			"country": "Ukraine",
			"links": links,
			**extra,
		}
	).insert(ignore_permissions=True)
	return doc.name


def build():
	"""Idempotent: the company address, a customer with an address and contact, a service item and a Nova Poshta rule."""
	company_address = _address(
		"NP Test Company Address",
		[{"link_doctype": "Company", "link_name": COMPANY}],
		is_your_company_address=1,
	)
	if not frappe.db.exists("Customer", CUSTOMER):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": CUSTOMER,
				"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}),
				"territory": frappe.db.get_value("Territory", {"is_group": 0}) or "All Territories",
			}
		).insert(ignore_permissions=True)
	customer_address = _address(
		"NP Test Customer Address", [{"link_doctype": "Customer", "link_name": CUSTOMER}]
	)
	if not frappe.db.exists("Contact", {"first_name": "Петро", "last_name": "Вигаданенко"}):
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Петро",
				"last_name": "Вигаданенко",
				"links": [{"link_doctype": "Customer", "link_name": CUSTOMER}],
				"phone_nos": [{"phone": "380000000002", "is_primary_mobile_no": 1}],
				"email_ids": [{"email_id": "np-recipient@example.com", "is_primary": 1}],
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Item", ITEM):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": ITEM,
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}),
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Price List", PRICE_LIST):
		frappe.get_doc(
			{
				"doctype": "Price List",
				"price_list_name": PRICE_LIST,
				"currency": "UAH",
				"selling": 1,
				"enabled": 1,
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Shipping Rule", RULE):
		frappe.get_doc(
			{
				"doctype": "Shipping Rule",
				"label": RULE,
				"shipping_rule_type": "Selling",
				"calculate_based_on": "Fixed",
				"shipping_amount": 0,
				"company": COMPANY,
				"account": frappe.db.get_value(
					"Account", {"company": COMPANY, "is_group": 0, "root_type": "Expense"}
				),
				"cost_center": frappe.db.get_value("Cost Center", {"company": COMPANY, "is_group": 0}),
				"np_delivery": 1,
			}
		).insert(ignore_permissions=True)
	return company_address, customer_address


def sales_order(rate=1000, submit=True, items_qty=1, **fields):
	company_address, customer_address = build()
	doc = frappe.get_doc(
		{
			"doctype": "Sales Order",
			"customer": CUSTOMER,
			"company": COMPANY,
			"currency": "UAH",
			"selling_price_list": PRICE_LIST,
			"transaction_date": nowdate(),
			"delivery_date": add_days(nowdate(), 3),
			"company_address": company_address,
			"customer_address": customer_address,
			"shipping_address_name": customer_address,
			"shipping_rule": RULE,
			"items": [{"item_code": ITEM, "qty": items_qty, "rate": rate}],
			**ORDER_FIELDS,
			**fields,
		}
	).insert(ignore_permissions=True)
	if submit:
		doc.submit()
	return doc


def delivery_note(order, qty=None):
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	doc = make_delivery_note(order.name)
	doc.company_address = order.company_address
	if qty:
		for row in doc.items:
			row.qty = qty
	doc.insert(ignore_permissions=True)
	doc.submit()
	return doc


def shipment(*notes, submit=True):
	from erpnext.stock.doctype.delivery_note.delivery_note import make_shipment

	doc = make_shipment(notes[0].name)
	for note in notes[1:]:
		doc.append(
			"shipment_delivery_note", {"delivery_note": note.name, "grand_total": note.base_grand_total}
		)
	doc.append("shipment_parcel", {"length": 30, "width": 20, "height": 10, "weight": 2, "count": 1})
	doc.insert(ignore_permissions=True)
	if submit:
		doc.submit()
	return doc
