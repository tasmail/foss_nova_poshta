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
