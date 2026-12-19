from foss_nova_poshta import hooks


def test_the_app_needs_erpnext_and_not_the_shop():
	assert hooks.required_apps == ["erpnext"]


def test_the_jobs():
	assert hooks.scheduler_events == {
		"daily_long": ["foss_nova_poshta.jobs.sync_directories"],
		"hourly": ["foss_nova_poshta.tracking.track_shipments"],
	}


def test_the_translations_have_two_columns():
	import csv
	from pathlib import Path

	path = Path(hooks.__file__).parent / "translations" / "uk.csv"
	rows = list(csv.reader(path.open(encoding="utf-8")))
	assert rows and all(len(row) == 2 and row[0] and row[1] for row in rows)


def test_the_cart_block_plugs_into_shop_delivery():
	assert hooks.shop_delivery_carriers == [
		{
			"carrier": "Nova Poshta",
			"applies": "foss_nova_poshta.cart.applies",
			"is_complete": "foss_nova_poshta.cart.is_complete",
			"script": "/assets/foss_nova_poshta/js/np_cart.js",
		}
	]
	assert not hasattr(hooks, "update_website_context") and "Quotation" not in hooks.doc_events


def test_the_delivery_shortcut_is_on_the_three_sales_documents():
	for doctype in ("Sales Order", "Delivery Note", "Sales Invoice"):
		scripts = hooks.doctype_js[doctype]
		assert "public/js/np_sales_doc.js" in (scripts if isinstance(scripts, list) else [scripts])
