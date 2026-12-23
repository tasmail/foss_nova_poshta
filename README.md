# foss_nova_poshta

Nova Poshta Delivery («Доставка Новою Поштою»): a Frappe/ERPNext v15 and v16 app that sends orders with Nova Poshta from the
standard ERPNext documents.

## What it does

- **Settings and accounts.** `Nova Poshta Settings` has the master switch (`enabled`, off by default: while off no job runs
  and no Nova Poshta button acts) and the choice to offer parcel lockers. `Nova Poshta Account` is one per Company: the API
  key of the Nova Poshta business account (a Password field, read only on the server), the sender loaded from Nova Poshta by
  the button "Load sender from Nova Poshta" (a choice when the key has several senders; the first contact person and the
  first address of the sender are taken), where parcels are handed over (a branch of the sender city or the sender address),
  and the defaults of a waybill (payer, payment method, cargo type, description, the box of a parcel locker, payment control,
  the pickup window). Both belong to System Manager and Stock Manager.
- **Directories.** `Nova Poshta City` and `Nova Poshta Branch` (branches, cargo branches and parcel lockers) are read-only
  copies of the carrier's directories, updated by a daily job and by the button "Update directories now". A branch that is
  gone from the carrier's answer is disabled, never deleted. The update uses the key of an enabled account.
- **Order fields.** A Shipping Rule ticked "Nova Poshta delivery" makes the Sales Order and the Quotation show the delivery
  block: to a branch, a parcel locker or the door, city, branch, address, recipient name and phone, cash on delivery or
  payment control. The standard mappers copy the block from the Quotation to the Sales Order and on to the Shipment; the
  result fields (waybill number, status) are never copied.
- **Waybill on the standard Shipment.** "Create > Shipment" from a Delivery Note of such an order fills the block, the pickup
  date and window and the amount to collect (the delivery notes minus the advance paid on their sales orders, each advance
  once). On the submitted Shipment, "Create waybill" asks Nova Poshta for the waybill (one seat per parcel; a parcel without
  its size takes the default box of the account), writes its number, cost, tracking address and status "Booked", shows the
  number on the Delivery Note and the Sales Order, and attaches the carrier's waybill PDF as a private file. "Print
  waybill" and "Print sticker" fetch the carrier's PDFs on the server and attach them. "Delete waybill" works while the
  parcel is not handed over. The delivery fields can be corrected on the submitted Shipment until a waybill exists; a
  Shipment with a waybill cannot be cancelled. The recipient's name must be in Ukrainian letters, at least two words.
  Making waybills follows the standard permissions of Shipment (Stock Manager, System Manager).
- **Tracking.** An hourly job asks Nova Poshta for the status of every open waybill (100 numbers per call, per account)
  and writes it to the Shipment (`tracking_status`: In Progress, Delivered or Returned; `status`: Booked or Completed; the
  carrier's text and code) and the carrier's text to the Delivery Note and the Sales Order. "Update status" does the same for
  one Shipment. A waybill deleted at the carrier is cleared; "Lost" is never set; the standard delivery status of the order
  and the note is not touched. A number the carrier does not find is no longer asked three days after the pickup date.
- **Tracking mail.** The app creates the Email Templates "Nova Poshta tracking number (uk)" and "(en)" and a
  Notification "Nova Poshta tracking number" on the Shipment (sent when the waybill number appears, to the delivery contact),
  switched off. They are created once and never changed by the app: switch the Notification on and edit the texts as you
  like.
- **Registry.** The Shipment list action "Add to Nova Poshta registry" puts the selected booked shipments of one company
  into one new carrier registry; its number is written to each of them (a list filter shows a registry), and "Print
  registry" attaches the carrier's registry PDF to the shipment.
- **Estimate.** "Estimate delivery" on a Sales Order and a Shipment shows the carrier's cost and the cash-on-delivery
  transfer fee; it writes nothing.
- **Returns.** A refused or uncollected parcel: the number of the carrier's return waybill is stored and its status
  followed. A delivered parcel the customer sends back: "Create return waybill" asks the carrier to bring it back to the
  sender's address; the return is then followed the same way. The stock and the money side stay standard (a sales return
  and, if needed, a credit note made by the staff).
- **Shop checkout** (with Webshop and the Shop Delivery app `foss_shop_delivery` installed; this app works without
  them). Shop Delivery lets the buyer choose the delivery rule in the cart. When the buyer picks a rule ticked "Nova
  Poshta delivery", the Nova Poshta block asks for:
  - the delivery (branch, parcel locker or the door);
  - the city (search), then the branch of that city or the address;
  - the recipient and the phone.

  The block shows the carrier's own cost as information; the price the buyer pays is the rule's. It saves only the
  delivery fields of the buyer's own cart. Shop Delivery holds the order while the block is incomplete, in the cart and
  on the server. This app plugs in with Shop Delivery's `shop_delivery_carriers` hook.
- **Consignment note print.** A Print Format "Товарно-транспортна накладна" of the Delivery Note (Jinja, the standard
  Letter Head and Print Style): supplier, consignee, payer, the date, the number, the item table with batches or serial
  numbers when present, the total, the transport fields of the Delivery Note when filled (transporter, driver, vehicle,
  transport document number and date) and the signature lines. It is a simplified layout; it does not claim to be an
  officially approved form.

How to check it on a test site: `docs/qa-test.md`.

## Security decisions

- The key is a Password field, read with `get_password` on the server only; it is never sent to the browser, logged, or put
  in an error text. Requests and answers of the carrier are not logged.
- No public route writes anything: every cart method is for signed-in users (a guest gets 403), takes no document name and
  acts on the session user's own draft cart, only on its delivery fields. Every Desk method checks the permission on the
  document it acts on.
- The carrier's PDF addresses hold the key: they are fetched on the server only; the browser opens the attached file.

## Development

Frappe and ERPNext v15 and v16. Unit tests need no bench: `pip install ruff==0.17.3 pytest==9.2.0 pytest-cov==7.1.0 tomli requests`,
then `ruff check . && ruff format --check . && pytest --cov`. `tests/integration` runs in CI on a real bench (Frappe and
ERPNext 15, MariaDB, Redis) against a fake Nova Poshta transport; on your own throwaway site: `NP_SITE=<site>
NP_SITES_PATH=<bench>/sites python -m pytest apps/foss_nova_poshta/tests/integration` from the `sites` folder. The answers
in `tests/fixtures/np` are written from the API documentation's examples with fictional data. Rules for contributors:
`AGENTS.md`.

## Licence

Copyright (c) 2026 Andrii Tkachenko. Licensed under the GNU AGPL-3.0-or-later; versions released before this change remain available under the MIT licence they were published with. See `LICENSE`.
No code is copied from other projects; the app does not reuse any code of the earlier Odoo modules of
FOSS-On-Line for Nova Poshta, only the knowledge of the public Nova Poshta API.
