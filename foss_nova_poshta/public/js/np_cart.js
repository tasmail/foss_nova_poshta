// The Nova Poshta block of the shop cart: city, branch or parcel locker (or the address), recipient. The Shop Delivery
// app loads this script, tells which carrier the chosen rule needs (`shop_delivery:rule`) and holds the order until the
// block reports it is complete (`shop_delivery:complete`); the server checks everything again.
// The texts come translated with the first answer of the server: a website page does not carry the app's translations.
$(() => {
	const M = "foss_nova_poshta.cart.";
	const CARRIER = "Nova Poshta";
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const t = (s) => (window.__ ? __(s) : s);
	let state = {};
	let timer = null;

	let $block = null;

	function field(label, control) {
		return `<label class="form-group d-block"><span class="small text-muted d-block mb-1">${t(label)}</span>${control}</label>`;
	}

	function build() {
		$block = $(`
		<div class="np-cart" style="display: none">
			<h6 class="mb-3">${t("Nova Poshta delivery")}</h6>
			${field(
				"Delivery type",
				`<select class="form-control np-service">
					<option value="To branch">${t("To branch")}</option>
					<option value="To parcel locker">${t("To parcel locker")}</option>
					<option value="To the door">${t("To the door")}</option>
				</select>`,
			)}
			${field(
				"City",
				`<input class="form-control np-city" list="np-city-list" autocomplete="off">
				<datalist id="np-city-list"></datalist>`,
			)}
			<div class="np-branch-group">
				${field(
					"Branch",
					`<input class="form-control np-branch-search mb-2" autocomplete="off" placeholder="${t("Branch number")}">
					<select class="form-control np-branch"></select>`,
				)}
			</div>
			<div class="np-door-group">
				${field("Street", `<input class="form-control np-street">`)}
				<div class="form-row">
					<div class="col">${field("House", `<input class="form-control np-house">`)}</div>
					<div class="col">${field("Flat", `<input class="form-control np-flat">`)}</div>
				</div>
			</div>
			${field("Recipient", `<input class="form-control np-name">`)}
			${field("Recipient phone", `<input class="form-control np-phone" type="tel">`)}
			<button class="btn btn-primary btn-sm np-save" type="button">${t("Save delivery")}</button>
			<p class="text-muted small mt-3 mb-0 np-estimate"></p>
		</div>`);
		bind();
	}

	let cities = {};

	function door() {
		return $block.find(".np-service").val() === "To the door";
	}

	function toggle_groups() {
		$block.find(".np-branch-group").toggle(!door());
		$block.find(".np-door-group").toggle(door());
	}

	function report() {
		$(document).trigger("shop_delivery:complete", [!!state.complete]);
	}

	function load_branches(selected) {
		const city = $block.find(".np-city").data("ref");
		const $select = $block.find(".np-branch").empty();
		if (!city || door()) return;
		frappe
			.call({
				method: M + "search_branches",
				type: "GET",
				args: {
					city,
					service_type: $block.find(".np-service").val(),
					txt: $block.find(".np-branch-search").val(),
				},
			})
			.then((r) => {
				(r.message || []).forEach((b) =>
					$select.append(`<option value="${esc(b.value)}">${esc(b.label)}</option>`),
				);
				if (selected) $select.val(selected);
			});
	}

	function render() {
		$block.toggle(!!state.np_rule);
		if (!state.np_rule) return;
		report();
		$block.find(".np-service").val(state.np_service_type || "To branch");
		$block.find(".np-city").val(state.city_label).data("ref", state.np_city);
		$block.find(".np-street").val(state.np_street);
		$block.find(".np-house").val(state.np_house);
		$block.find(".np-flat").val(state.np_flat);
		$block.find(".np-name").val(state.np_recipient_name);
		$block.find(".np-phone").val(state.np_recipient_phone);
		toggle_groups();
		if (state.np_branch) {
			$block
				.find(".np-branch")
				.html(`<option value="${esc(state.np_branch)}">${esc(state.branch_label)}</option>`);
		} else {
			load_branches();
		}
		show_estimate();
	}

	function show_estimate() {
		const $e = $block.find(".np-estimate").text("");
		if (!state.complete) return;
		frappe.call({ method: M + "estimate", type: "GET" }).then((r) => {
			if (!r.message) return;
			$e.text(
				t(
					"Nova Poshta's own delivery cost for this order is about {0} UAH; it is paid as the delivery terms say.",
				).replace("{0}", format_number(r.message.cost, null, 2)),
			);
		});
	}

	function load($slot) {
		return frappe.call({ method: M + "get_delivery", type: "GET" }).then((r) => {
			state = r.message || {};
			if (!$block) {
				Object.assign((frappe._messages = frappe._messages || {}), state.messages || {});
				build();
			}
			if (!$.contains(document, $block[0])) $slot.append($block);
			render();
		});
	}

	function bind() {
		// Anything typed after the last save must be saved before the order can be placed.
		$block.on("input change", "input, select", () => {
			state.complete = false;
			report();
		});
		$block.on("change", ".np-service", () => {
			toggle_groups();
			load_branches();
		});
		$block.on("input", ".np-city", function () {
			const label = $(this).val();
			if (cities[label]) {
				$(this).data("ref", cities[label]);
				$block.find(".np-branch-search").val("");
				return load_branches();
			}
			$(this).data("ref", "");
			clearTimeout(timer);
			timer = setTimeout(() => {
				if (label.trim().length < 2) return;
				frappe.call({ method: M + "search_cities", type: "GET", args: { txt: label } }).then((r) => {
					cities = {};
					const $list = $block.find("#np-city-list").empty();
					(r.message || []).forEach((c) => {
						cities[c.label] = c.value;
						$list.append(`<option value="${esc(c.label)}">`);
					});
				});
			}, 300);
		});
		$block.on("input", ".np-branch-search", () => {
			clearTimeout(timer);
			timer = setTimeout(() => load_branches(), 300);
		});
		$block.on("click", ".np-save", function () {
			const values = {
				np_service_type: $block.find(".np-service").val(),
				np_city: $block.find(".np-city").data("ref") || "",
				np_branch: door() ? "" : $block.find(".np-branch").val() || "",
				np_street: $block.find(".np-street").val(),
				np_house: $block.find(".np-house").val(),
				np_flat: $block.find(".np-flat").val(),
				np_recipient_name: $block.find(".np-name").val(),
				np_recipient_phone: $block.find(".np-phone").val(),
			};
			frappe.call({ method: M + "save_delivery", args: { values }, btn: $(this) }).then((r) => {
				state = r.message || state;
				render();
			});
		});
	}

	$(document).on("shop_delivery:rule", (e, delivery) => {
		if (delivery.carrier !== CARRIER) return $block && $block.hide();
		load(delivery.$slot);
	});
});
