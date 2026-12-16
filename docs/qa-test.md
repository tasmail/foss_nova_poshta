# Testing the app on a QA site

For a person with administrator access to a **test site** (never production) with ERPNext and the app installed. The
steps marked **key** need the key of a real Nova Poshta business account: the owner types it into the account page
himself; it is never written into a chat, a file or a command line. Every waybill made during QA is deleted the same day.

## 1. Settings, account and directories

1. Open **Nova Poshta Settings**: the switch is off. Open **Nova Poshta Account**, new: Company, the key, save. The key
   field shows only dots after saving.
2. Press "Load sender from Nova Poshta" while the switch is off: a message says Nova Poshta is switched off.
3. Switch it on in Settings, save. **key**: "Load sender from Nova Poshta" fills the sender, contact person, phone and
   address (a choice appears when the key has several senders).
4. Press "Update directories now" in Settings: after a few minutes **Nova Poshta City** and **Nova Poshta Branch** are
   filled, "Last directory update" is set. Switch "Include parcel lockers" off and update again: the parcel lockers are
   disabled, not deleted.
5. In the account choose the sender city and a branch: only the branches of that city are offered; save.
6. As a user with the Sales User role only: the account and the settings cannot be opened.

## 2. Order and waybill

1. Create a Shipping Rule (selling, any price) and tick "Nova Poshta delivery". On a new Sales Order pick it: the Nova
   Poshta block appears (it is hidden with another rule). Fill a city, a branch (only branches of the city are offered; for
   "To parcel locker" only parcel lockers), a fictional recipient in Ukrainian letters and a phone. Submit.
2. Make a Delivery Note from it and submit; then "Create > Shipment": the block, the pickup date and the amount to collect
   are filled. Add a parcel, save, submit.
3. **key**: "Create waybill": the number, cost and status "Booked" appear, the waybill PDF is attached; the Delivery Note
   and the Sales Order show the number. "Print sticker" attaches and opens the 100x100 sticker.
4. Change the branch on the submitted Shipment and save: refused while the waybill exists. Cancel: refused.
5. **key**: "Delete waybill": the fields are cleared, the PDFs removed; the same day, check in the Nova Poshta cabinet that
   it is gone. Repeat with "To the door", with "To parcel locker", with two parcels, with payment control.
6. As a Stock User: the waybill buttons are refused.

## 3. Tracking and the mail

1. **key**: on a Shipment with a waybill press "Update status": the carrier's status text and code appear on the
   Shipment, the Delivery Note and the Sales Order.
2. In **Notification** "Nova Poshta tracking number" is off. Switch it on, give the Delivery Note's contact a test mailbox
   you own, make a new waybill: the mail with the number is queued (Email Queue) in the standard mail wrapper.
3. In **Scheduled Job Type** the hourly `track_shipments` and the daily `sync_directories` are listed.

## 4. Registry, estimate, returns

1. **key**: in the Shipment list select two booked shipments of one company, "Add to Nova Poshta registry": one registry
   number on both; "Print registry" on one of them attaches the registry PDF.
2. **key**: "Estimate delivery" on the Sales Order and on the Shipment: a dialog with the delivery cost and the transfer
   fee; nothing on the document changes.
3. **key**: on a delivered shipment "Create return waybill": the return number appears; after the next hourly run the
   return waybill number and its status. A refused parcel shows the return number by itself.

## 5. Shop checkout (a site with Webshop and the Shop Delivery app)

1. Add the Nova Poshta Shipping Rule to the shop's shipping rules (with the country of the test addresses). Sign in as a
   test customer, add an item, open the cart and choose the Nova Poshta rule in the "Delivery" block: the Nova Poshta
   block opens under it, with the recipient and phone of the customer's contact (1280 and 375 px wide, Ukrainian and
   English). Every text of the block and every field label is in the site's language, and the labels stay visible
   when a field is filled. With another rule it is hidden.
2. Type two letters of a city, pick it, pick a branch (or a parcel locker, or the door and an address), the recipient and
   the phone, "Save delivery". **key**: the carrier's estimated cost is shown below. A Latin name or a foreign phone is
   refused; changing the branch after saving disables "Place order" until the block is saved again.
3. Without a branch "Place order" is disabled; forcing it is refused by the server. With the block complete the order is
   placed and the Sales Order carries the delivery fields.
4. `curl -s -o /dev/null -w '%{http_code}' -X POST <site>/api/method/foss_nova_poshta.cart.save_delivery` without a
   session answers 403; `<site>/assets/foss_nova_poshta/js/np_cart.js` answers 200.

## 6. Consignment note print

1. On a submitted Delivery Note: Print, choose "Товарно-транспортна накладна": supplier, consignee, payer, date, number,
   items and total, the signature lines, with the header and footer of the site's Letter Head ("No Letterhead" hides
   them). The addresses are one line each, without empty parts or doubled commas.
2. Fill the transporter, the vehicle number and the transport document number and date on the Delivery Note: they appear
   in the print. PDF download works.
