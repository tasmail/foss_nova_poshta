import json

import pytest

from foss_nova_poshta.np_api import client as client_module
from foss_nova_poshta.np_api.client import API_URL, RETRY_MESSAGE, Client, NovaPoshtaError, error_from_answer
from tests.fakes import FAKE_KEY, FakeTransport, failure, fixture


def test_a_call_sends_one_json_post_with_the_key_in_the_body_and_a_timeout():
	transport = FakeTransport({"Address.getCities": fixture("address_getCities")})
	rows = Client(FAKE_KEY, transport=transport).call("Address", "getCities", {"FindByString": "Ви"})
	assert [r["Description"] for r in rows] == ["Вигадане", "Казкове"]
	(request,) = transport.requests
	assert request["url"] == API_URL and request["timeout"] == client_module.TIMEOUT
	assert request["apiKey"] == FAKE_KEY and request["methodProperties"] == {"FindByString": "Ви"}


def test_a_call_may_ask_for_its_own_timeout():
	transport = FakeTransport({"A.b": {"success": True, "data": []}})
	Client(FAKE_KEY, transport=transport).call("A", "b", timeout=5)
	assert transport.requests[0]["timeout"] == 5


def test_the_key_is_not_in_the_repr():
	assert FAKE_KEY not in repr(Client(FAKE_KEY))


def test_a_branch_error_gets_its_plain_message():
	transport = FakeTransport({"InternetDocument.save": fixture("error_branch_not_found")})
	with pytest.raises(NovaPoshtaError) as caught:
		Client(FAKE_KEY, transport=transport).call("InternetDocument", "save")
	assert "recipient's Nova Poshta branch was not found" in caught.value.message
	assert caught.value.codes == ("20000201552",) and not caught.value.retry


def test_the_sender_branch_error_and_dict_shaped_codes():
	error = error_from_answer({"errors": {"a": "x"}, "errorCodes": {"a": "20000201382"}})
	assert "sender's Nova Poshta branch" in error.message


def test_another_error_shows_the_carrier_text_and_never_the_key():
	transport = FakeTransport({"A.b": failure("API key expired", codes=["20000201204"])})
	with pytest.raises(NovaPoshtaError) as caught:
		Client(FAKE_KEY, transport=transport).call("A", "b")
	assert caught.value.message == "Nova Poshta: API key expired"
	assert FAKE_KEY not in str(caught.value)


def test_an_error_without_text():
	assert error_from_answer({"success": False}).message == "Nova Poshta: Nova Poshta refused the request."


def test_a_broken_answer_asks_to_retry():
	transport = FakeTransport({"A.b": "not a dict"})
	with pytest.raises(NovaPoshtaError) as caught:
		Client(FAKE_KEY, transport=transport).call("A", "b")
	assert caught.value.retry and caught.value.message == RETRY_MESSAGE


def test_data_that_is_not_a_list_is_empty():
	transport = FakeTransport({"A.b": {"success": True, "data": {"x": 1}}})
	assert Client(FAKE_KEY, transport=transport).call("A", "b") == []


def test_pages_until_a_short_page():
	pages = [
		{"success": True, "data": [{"Ref": f"{p}-{i}"} for i in range(n)]} for p, n in enumerate((2, 2, 1))
	]
	transport = FakeTransport({"A.b": pages})
	rows = list(Client(FAKE_KEY, transport=transport).pages("A", "b", {"X": "1"}, limit=2))
	assert len(rows) == 5
	assert [c["Page"] for c in transport.calls("A.b")] == ["1", "2", "3"]
	assert all(c["Limit"] == "2" and c["X"] == "1" for c in transport.calls("A.b"))


def test_pages_stop_when_the_server_repeats_a_page():
	page = {"success": True, "data": [{"Ref": 1}, {"Ref": 2}]}
	transport = FakeTransport({"A.b": lambda props: page})
	assert len(list(Client(FAKE_KEY, transport=transport).pages("A", "b", limit=2))) == 2


class FakeResponse:
	def __init__(self, payload):
		self.payload = payload

	def json(self):
		if isinstance(self.payload, Exception):
			raise self.payload
		return self.payload


def test_the_http_transport_posts_json(monkeypatch):
	import requests

	seen = {}

	def post(url, data, timeout, headers):
		seen.update(url=url, data=json.loads(data), timeout=timeout, headers=headers)
		return FakeResponse({"success": True, "data": []})

	monkeypatch.setattr(requests, "post", post)
	assert client_module.http_transport(API_URL, b'{"a": 1}', 7) == {"success": True, "data": []}
	assert seen["timeout"] == 7 and seen["headers"]["Content-Type"] == "application/json"


@pytest.mark.parametrize("failure_kind", ["timeout", "connection", "not json"])
def test_the_http_transport_turns_network_failures_into_a_retry(monkeypatch, failure_kind):
	import requests

	def post(url, data, timeout, headers):
		if failure_kind == "timeout":
			raise requests.Timeout("slow")
		if failure_kind == "connection":
			raise requests.ConnectionError("down")
		return FakeResponse(ValueError("html"))

	monkeypatch.setattr(requests, "post", post)
	with pytest.raises(NovaPoshtaError) as caught:
		client_module.http_transport(API_URL, b"{}", 1)
	assert caught.value.retry


def test_errors_given_as_a_dict():
	assert error_from_answer({"errors": {"0": "Bad weight"}}).message == "Nova Poshta: Bad weight"
