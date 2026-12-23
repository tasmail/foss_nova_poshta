# AGENTS.md

Rules for AI coding agents and humans working in this repository. The plan of the app is `docs/nova-poshta/plan.md` in
`tasmail/erpnext-infra`; the rules of that repository's `AGENTS.md` apply here too.

## Scope and status

The app adds Nova Poshta delivery to ERPNext v15 and v16 on top of the standard documents: the Shipment carries the waybill, the
Sales Order, Quotation, Delivery Note and Shipping Rule get a few custom fields, the carrier's PDFs are attached files,
the tracking mail is a standard Notification. The only DocTypes of the app are its settings, one account per Company and
the carrier's directories (cities and branches). The work goes in milestones M1 to M6 of the plan, one pull request each.
Do not add a feature, a setting, a DocType or an endpoint beyond the plan without the owner's word; prefer the standard
ERPNext document to a new one.

## How work is done

1. **Analysis**, **grilling** of open decisions, a written **plan** and its **independent review** (see the plan repository).
2. **Implementation** on a branch, one milestone per pull request.
3. The pull request is reviewed on its exact head by an independent reviewer; a later commit needs a new review.
4. **Merge** only on the owner's command, only the reviewed head, after checking the PR state and CI.
5. **Deploy** (a build, installing the app on a site) only on the owner's explicit command, QA before production.

Nothing is pushed to `main`; check a PR with `gh pr view <n> --json state,headRefName` before touching it, and never reuse a
merged or closed branch.

## Rules

- **English everywhere** in the repository: code, comments, commits, PRs, docs, messages. No AI attribution, no
  `Co-Authored-By`, no session links, no model names.
- **The API key never leaves the server.** It is a Password field read with `get_password` on the server only; it is never
  logged, never put in a URL the browser sees, never in an error text, a fixture, CI or a commit. Requests and answers of the
  carrier are not logged (they hold personal data of recipients).
- **No code from the Odoo modules** (`foss-extra-addons`): the app is a rewrite; only the knowledge of the public Nova Poshta
  API is reused. Code copied from any other project is named in the README with its licence.
- **No public write route.** A guest never writes; a signed-in website user writes only the delivery fields of their own
  cart, never a document named by the browser.
- **Fixtures are fiction.** `tests/fixtures/np/*.json` hold answers written from the API documentation's examples, with fake
  references, names, phones and addresses; `tests/test_fixtures.py` fails on anything that looks real.
- Customer texts carry no technical detail (no API names, references or file paths).
- **Do not claim what is not true** in the README or any text.

## Code conventions

- Frappe and ERPNext v15 and v16, flit, Python `>=3.10`; `dependencies = []` in `pyproject.toml`.
- **Tabs**, line length 110 (`ruff format`).
- Commit messages: one imperative English sentence without a prefix ("Add ...", "Fix ..."), one logical change per commit.
- Logic lives in `foss_nova_poshta/np_api/`, which never imports Frappe: the client with an injectable transport, the payload
  builders, the status table. The files that import Frappe (the DocType controllers, `jobs.py`, `frappe_glue.py`) stay thin,
  are omitted from the coverage gate in `pyproject.toml`, and run in the integration job of CI against a fake transport.
- Unit tests run without a bench; `tests/integration` runs in the bench job of CI and is skipped without Frappe.
- Format and lint locally before a push; CI runs `ruff check`, `ruff format --check` and `pytest --cov` (gate 90 percent).
