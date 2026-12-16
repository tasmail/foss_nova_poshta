app_name = "foss_nova_poshta"
app_title = "Nova Poshta Delivery"
app_publisher = "FOSS-On-Line"
app_description = "Nova Poshta Delivery: Nova Poshta waybills, tracking and shop checkout for ERPNext"
app_email = "foss@foss.ua"
app_license = "mit"

required_apps = ["erpnext"]

# Every job returns at once while Nova Poshta Settings is switched off.
scheduler_events = {
	"daily_long": ["foss_nova_poshta.jobs.sync_directories"],
}
