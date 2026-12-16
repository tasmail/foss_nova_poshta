"""The Nova Poshta API v2.0 client: one JSON POST per call, an injectable transport, a timeout on every call.

This module never imports Frappe. The key is sent in the request body only; it never appears in an error, a log line or a
URL that this module returns.
"""

import json

API_URL = "https://api.novaposhta.ua/v2.0/json/"
TIMEOUT = 10  # seconds, for every call unless a call asks for another

# The two error codes with a plain message of their own (the branch is closed or does not exist).
BRANCH_ERRORS = {
	"20000201382": "The sender's Nova Poshta branch was not found. Check that the branch is open and choose another one if it is not.",
	"20000201552": "The recipient's Nova Poshta branch was not found. Check that the branch is open and choose another one if it is not.",
}
RETRY_MESSAGE = "Nova Poshta does not answer now. Nothing was changed; try again in a few minutes."


class NovaPoshtaError(Exception):
	"""An error to show to the user as it is: the carrier's own text, or one of our plain texts. Never holds the key."""

	def __init__(self, message, codes=(), retry=False):
		super().__init__(message)
		self.message = message
		self.codes = tuple(str(code) for code in codes)
		self.retry = retry


def http_transport(url, body, timeout):
	"""POST `body` (bytes) to `url` and return the decoded JSON answer; a network failure asks the user to retry."""
	import requests

	try:
		response = requests.post(
			url, data=body, timeout=timeout, headers={"Content-Type": "application/json"}
		)
	except requests.RequestException:
		raise NovaPoshtaError(RETRY_MESSAGE, retry=True) from None
	try:
		return response.json()
	except ValueError:
		raise NovaPoshtaError(RETRY_MESSAGE, retry=True) from None


def http_pdf(url, timeout):
	"""GET the carrier's PDF; the URL holds the key, so no error text of the network library is passed on."""
	import requests

	try:
		response = requests.get(url, timeout=timeout)
	except requests.RequestException:
		raise NovaPoshtaError(RETRY_MESSAGE, retry=True) from None
	return response.content if response.status_code == 200 else b""


PDF_MESSAGE = "Nova Poshta did not return the PDF. Try again in a few minutes."


def error_from_answer(answer):
	"""The error of a failed answer in plain words: one of the branch texts, or the carrier's own messages."""
	codes = answer.get("errorCodes") or []
	if isinstance(codes, dict):
		codes = list(codes.values())
	codes = [str(code) for code in codes]
	for code in codes:
		if code in BRANCH_ERRORS:
			return NovaPoshtaError(BRANCH_ERRORS[code], codes)
	errors = answer.get("errors") or []
	if isinstance(errors, dict):
		errors = list(errors.values())
	text = "; ".join(str(error) for error in errors if error) or "Nova Poshta refused the request."
	# No "Nova Poshta: " prefix: the message box is titled "Nova Poshta" (translated), the carrier's text is its own.
	return NovaPoshtaError(text, codes)


class Client:
	def __init__(self, api_key, transport=None, url=API_URL, timeout=TIMEOUT, pdf_transport=None):
		self._api_key = api_key or ""
		self._transport = transport or http_transport
		self._pdf_transport = pdf_transport or http_pdf
		self._url = url
		self._timeout = timeout

	def __repr__(self):
		return "Client(<key hidden>)"

	def call(self, model, method, properties=None, timeout=None):
		"""One API call; returns the `data` list of a successful answer, raises `NovaPoshtaError` otherwise."""
		body = {
			"apiKey": self._api_key,
			"modelName": model,
			"calledMethod": method,
			"methodProperties": properties or {},
		}
		answer = self._transport(
			self._url, json.dumps(body, ensure_ascii=False).encode(), timeout or self._timeout
		)
		if not isinstance(answer, dict):
			raise NovaPoshtaError(RETRY_MESSAGE, retry=True)
		if not answer.get("success"):
			raise error_from_answer(answer)
		data = answer.get("data")
		return data if isinstance(data, list) else []

	def pdf(self, url_template):
		"""A carrier PDF by an address template with `{key}`; raises unless the answer is a PDF."""
		content = self._pdf_transport(url_template.format(key=self._api_key), self._timeout * 3)
		if not content or not content.startswith(b"%PDF"):
			raise NovaPoshtaError(PDF_MESSAGE, retry=True)
		return content

	def pages(self, model, method, properties=None, limit=500):
		"""Every row of a paged directory call: pages 1, 2, ... until a page is shorter than `limit`."""
		page, previous = 1, None
		while True:
			rows = self.call(model, method, {**(properties or {}), "Page": str(page), "Limit": str(limit)})
			if rows and rows[0] == previous:
				return  # the server ignores paging and repeats the same page
			yield from rows
			if len(rows) < limit:
				return
			page, previous = page + 1, rows[0]
