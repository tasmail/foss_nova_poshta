// The Nova Poshta block of the shop cart: city, branch or parcel locker (or the address), recipient; shown only while
// the chosen delivery is a Nova Poshta one. The server checks everything again and refuses an incomplete order.
$(() => {
	if (!document.querySelector(".cart-container")) return;
	const M = "foss_nova_poshta.cart.";
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const t = (s) => (window.__ ? __(s) : s);
	let state = {};
	let timer = null;

	const $block = $(`
		<div class="mb-3 frappe-card p-5 np-cart" style="display: none">
			<h6 class="mb-3">${t("Nova Poshta delivery")}</h6>
			<div class="form-group">
				<select class="form-control np-service">
					<option value="To branch">${t("To branch")}</option>
					<option value="To parcel locker">${t("To parcel locker")}</option>
					<option value="To the door">${t("To the door")}</option>
				</select>
			</div>
			<div class="form-group">
				<input class="form-control np-city" list="np-city-list" autocomplete="off" placeholder="${t("City")}">
				<datalist id="np-city-list"></datalist>
			</div>
			<div class="form-group np-branch-group">
				<input class="form-control np-branch-search mb-2" autocomplete="off" placeholder="${t("Branch number")}">
				<select class="form-control np-branch"></select>
			</div>
			<div class="np-door-group">
				<div class="form-group"><input class="form-control np-street" placeholder="${t("Street")}"></div>
				<div class="form-row">
					<div class="form-group col"><input class="form-control np-house" placeholder="${t("House")}"></div>
					<div class="form-group col"><input class="form-control np-flat" placeholder="${t("Flat")}"></div>
				</div>
			</div>
			<div class="form-group"><input class="form-control np-name" placeholder="${t("Recipient")}"></div>
			<div class="form-group"><input class="form-control np-phone" type="tel" placeholder="${t("Recipient phone")}"></div>
			<button class="btn btn-primary btn-sm np-save" type="button">${t("Save delivery")}</button>
			<p class="text-muted small mt-3 mb-0 np-estimate"></p>
		</div>`);

	let cities = {};

	function door() {
		return $block.find(".np-service").val() === "To the door";
	}

	function toggle_groups() {
		$block.find(".np-branch-group").toggle(!door());
		$block.find(".np-door-group").toggle(door());
	}

	function gate() {
		const blocked = !!(state.np_rule && !state.complete);
		$(".btn-place-order, .btn-request-for-quotation").prop("disabled", blocked);
	}

	function load_branches(selected) {
		const city = $block.find(".np-city").data("ref");
		const $select = $block.find(".np-branch").empty();
		if (!city || door()) return;
		frappe
			.call({
				method: M + "search_branches",
				type: "GET",
				args: { city, service_type: $block.find(".np-service").val(), txt: $block.find(".np-branch-search").val() },
			})
			.then((r) => {
				(r.message || []).forEach((b) =>
					$select.append(`<option value="${esc(b.value)}">${esc(b.label)}</option>`)
				);
				if (selected) $select.val(selected);
			});
	}

	function render() {
		const $host = $(".cart-payment-addresses");
		if (!$host.length) return;
		if (!$.contains(document, $block[0])) $host.prepend($block);
		$block.toggle(!!state.np_rule);
		gate();
		if (!state.np_rule) return;
		$block.find(".np-service").val(state.np_service_type || "To branch");
		$block.find(".np-city").val(state.city_label).data("ref", state.np_city);
		$block.find(".np-street").val(state.np_street);
		$block.find(".np-house").val(state.np_house);
		$block.find(".np-flat").val(state.np_flat);
		$block.find(".np-name").val(state.np_recipient_name);
		$block.find(".np-phone").val(state.np_recipient_phone);
		toggle_groups();
		if (state.np_branch) {
			$block.find(".np-branch").html(`<option value="${esc(state.np_branch)}">${esc(state.branch_label)}</option>`);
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
				t("Nova Poshta's own delivery cost for this order is about {0} UAH; it is paid as the delivery terms say.").replace(
					"{0}",
					format_number(r.message.cost, null, 2)
				)
			);
		});
	}

	function load() {
		return frappe.call({ method: M + "get_delivery", type: "GET" }).then((r) => {
			state = r.message || {};
			render();
		});
	}

	// Anything typed after the last save must be saved before the order can be placed.
	$block.on("input change", "input, select", () => {
		state.complete = false;
		gate();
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

	// Stock Webshop 15 picks the shipping rule itself; a shop whose cart lets the buyer choose a rule calls
	// apply_shipping_rule, and the block follows the new rule.
	const cart = window.webshop && webshop.webshop && webshop.webshop.shopping_cart;
	if (cart && cart.apply_shipping_rule) {
		const apply = cart.apply_shipping_rule;
		cart.apply_shipping_rule = function () {
			return apply.apply(this, arguments).then(load);
		};
	}
	load();
});
