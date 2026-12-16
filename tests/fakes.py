"""A fake Nova Poshta transport: answers from `tests/fixtures/np`, records every request, never touches the network."""

import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "np"
FAKE_KEY = "fake-key-for-tests"


def fixture(name):
	return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def failure(*errors, codes=()):
	return {"success": False, "data": [], "errors": list(errors), "errorCodes": list(codes), "warnings": []}


class FakeTransport:
	"""`answers` maps "Model.method" to an answer dict, a list of answers (one per call), or a function of the
	method properties that returns an answer."""

	def __init__(self, answers=None):
		self.answers = dict(answers or {})
		self.requests = []

	def __call__(self, url, body, timeout):
		request = json.loads(body.decode())
		self.requests.append({"url": url, "timeout": timeout, **request})
		answer = self.answers[f"{request['modelName']}.{request['calledMethod']}"]
		if callable(answer):
			return answer(request["methodProperties"])
		if isinstance(answer, list):
			return answer.pop(0)
		return answer

	def calls(self, name):
		return [
			r["methodProperties"] for r in self.requests if f"{r['modelName']}.{r['calledMethod']}" == name
		]
