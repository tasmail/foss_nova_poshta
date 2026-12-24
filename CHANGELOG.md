# Changelog

## Unreleased

- Frappe 16: the "Delivery" workspace is on the ERPNext rail (a `Dock` mounted on ERPNext); uninstall removes it.

- "Delivery > Create waybill" (or "Open waybill N") on the submitted Sales Order, Delivery Note and Sales Invoice opens
  the Shipment of the document's delivery note or makes one with the stock mapper; the waybill number and status also
  reach the Sales Invoice (field, list column, filter, form line); the Shipment shows whether its invoices are paid.

- The "Delivery" workspace (shipments, delivery problems, settings and the sales documents), the "Delivery problems"
  report (shipments returned or with a failed delivery attempt) and a hint on every Nova Poshta input field.

- The licence is now AGPL-3.0-or-later; releases published before this change stay under MIT.

- The cart's Nova Poshta cost estimate shows again: the server sends the cost formatted by the site's number format, as a
  website page has no Desk number helpers.
- The TTN print format's `modified` is bumped, so `bench migrate` loads its new template (Letter Head, one-line
  addresses) on sites that already have it.
- Fixes from QA: the cart block's texts come translated from the server (a website page has no app translations), its
  fields have visible labels, and a carrier error no longer starts with an untranslated "Nova Poshta: ". The TTN
  prints the site's Letter Head, header and footer (hidden by "No Letterhead"), and its addresses without empty parts.
- A user without the right to read Nova Poshta Settings (a Sales User, a Stock User) no longer gets a permission error
  on every submitted sales document and Shipment: the forms ask the server only whether Nova Poshta is switched on.

- M6: the Print Format "Товарно-транспортна накладна" of the Delivery Note.

- M5: the Nova Poshta block of the Webshop cart: city and branch search, the one write on the buyer's own cart, and the
  carrier's estimate as information. It plugs into the Shop Delivery app (rule choice and order gate) with its
  `shop_delivery_carriers` hook. CI runs with and without the shop.

- M4: the registry (list action, registry PDF), the price estimate in the Desk, returns (the number of the carrier's
  return of a refused parcel, a return order for a delivered one, both tracked).

- M3: tracking (the hourly job and "Update status"), the status table, the status on the Delivery Note and the Sales
  Order, the tracking Email Templates and the Notification (off).

- M2: the delivery fields of the Sales Order, Quotation, Shipping Rule, Shipment and Delivery Note; the waybill on the
  standard Shipment (create, delete, seats, cash on delivery or payment control, the advance deduction) and the carrier's
  waybill and sticker PDFs attached on the server.

- M1: the repository, CI, the Nova Poshta API client with an injectable transport, `Nova Poshta Settings`, `Nova Poshta
  Account` (one per Company, the sender loaded from Nova Poshta), the city and branch directories and their daily update.
  Not released and not installed on any site.
