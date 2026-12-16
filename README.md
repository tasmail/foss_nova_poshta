# foss_nova_poshta

Nova Poshta Delivery («Доставка Новою Поштою»): a Frappe/ERPNext v15 app that sends orders with Nova Poshta from the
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

How to check it on a test site: `docs/qa-test.md`.

## Security decisions

- The key is a Password field, read with `get_password` on the server only; it is never sent to the browser, logged, or put
  in an error text. Requests and answers of the carrier are not logged.
- No public route writes anything.

## Development

Frappe and ERPNext v15 only. Unit tests need no bench: `pip install ruff==0.17.3 pytest==9.2.0 pytest-cov==7.1.0 tomli requests`,
then `ruff check . && ruff format --check . && pytest --cov`. `tests/integration` runs in CI on a real bench (Frappe and
ERPNext 15, MariaDB, Redis) against a fake Nova Poshta transport; on your own throwaway site: `NP_SITE=<site>
NP_SITES_PATH=<bench>/sites python -m pytest apps/foss_nova_poshta/tests/integration` from the `sites` folder. The answers
in `tests/fixtures/np` are written from the API documentation's examples with fictional data. Rules for contributors:
`AGENTS.md`.

## Licence

MIT, see `LICENSE`. No code is copied from other projects; the app does not reuse any code of the earlier Odoo modules of
FOSS-On-Line for Nova Poshta, only the knowledge of the public Nova Poshta API.
