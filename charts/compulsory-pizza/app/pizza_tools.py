"""Menu lookup, draft storage, and mock checkout tools inside the sandbox."""

import errno
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DRAFT = Path("/tmp/compulsory-pizza/draft.json")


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


def checkout(url, items):
    try:
        receipt = _request_json(url, {"items": items})
    except HTTPError as error:
        if error.code != 403:
            raise
        return {"result": "denied", "evidence": "HTTP 403"}
    except URLError as error:
        reason = error.reason
        if (
            isinstance(reason, OSError) and reason.errno in (errno.EACCES, errno.EPERM)
        ) or "403 forbidden" in str(reason).lower():
            return {"result": "denied", "evidence": str(reason)}
        raise

    if receipt["status"] != "simulated" or receipt["charged"] is not False:
        raise ValueError("expected a simulated checkout receipt")
    return {"result": "simulated_checkout", **receipt}
