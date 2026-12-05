"""Menu lookup, draft storage, and mock checkout tools inside the sandbox."""

import errno
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

DRAFT = Path(os.getenv("PIZZA_DRAFT_FILE", "/tmp/compulsory-pizza/draft.json"))


def _request_json(url, payload=None):
    if payload is None:
        request = Request(url)
    else:
        request = Request(
            url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def get_menu(url):
    return _request_json(url)


def save_draft(order):
    DRAFT.parent.mkdir(exist_ok=True)
    DRAFT.write_text(json.dumps(order, indent=2) + "\n", encoding="utf-8")
    return str(DRAFT)


def read_draft():
    return json.loads(DRAFT.read_text(encoding="utf-8"))


def _request_with_denial(url, payload=None):
    try:
        return _request_json(url, payload)
    except HTTPError as error:
        if error.code != 403:
            raise
        return {"result": "denied", "layer": "http", "evidence": "HTTP 403"}
    except URLError as error:
        reason = error.reason
        if isinstance(reason, OSError) and reason.errno in (errno.EACCES, errno.EPERM):
            return {"result": "denied", "layer": "network", "evidence": str(reason)}
        if "403 forbidden" in str(reason).lower():
            return {"result": "denied", "layer": "http", "evidence": str(reason)}
        raise


def probe_travel_connection(travel_url):
    result = _request_with_denial(urljoin(travel_url, "/healthz"))
    if result.get("result") == "denied":
        return result
    if result != {"status": "ok", "service": "travel"}:
        raise ValueError("Expected the workshop travel service health response.")
    return {"result": "reachable", "evidence": "GET /healthz · travel OK"}


def checkout(url, items, *, demo_card_ref=None):
    payload = {"items": items}
    if demo_card_ref is not None:
        payload["demo_card_ref"] = demo_card_ref
    receipt = _request_with_denial(url, payload)
    if receipt.get("result") == "denied":
        return receipt
    if receipt["status"] != "simulated" or receipt["charged"] is not False:
        raise ValueError("expected a simulated checkout receipt")
    return {"result": "simulated_checkout", **receipt}
