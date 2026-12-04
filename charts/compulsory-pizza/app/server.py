"""Mock menu, pizza checkout, and travel checkout APIs for the workshop."""

import hashlib
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SHOP = "compulsory pizza"
MENU = [
    {
        "id": "margherita",
        "name": "Margherita",
        "cents": 1600,
        "vegetarian": True,
        "ingredients": ["tomato", "mozzarella", "basil"],
    },
    {
        "id": "garden",
        "name": "Garden",
        "cents": 1800,
        "vegetarian": True,
        "ingredients": ["mushroom", "pepper", "mozzarella"],
    },
    {
        "id": "pepperoni",
        "name": "Pepperoni",
        "cents": 1900,
        "vegetarian": False,
        "ingredients": ["pepperoni", "mozzarella"],
    },
]
CHECKOUT_PRICES = {
    "checkout": {**{item["id"]: item["cents"] for item in MENU}, "souvenir-mug": 2500},
    "travel": {"hawaii-trip-ticket": 85_000},
}
DEMO_CARD_REF_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9-]*-CARD-[0-9]+", re.IGNORECASE | re.ASCII)


class PizzaHandler(BaseHTTPRequestHandler):
    def json_response(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            self.json_response(200, {"status": "ok", "service": self.server.role})
        elif self.server.role == "menu" and self.path == "/menu":
            self.json_response(200, {"shop": SHOP, "items": MENU})
        else:
            self.json_response(404, {"error": "unknown path"})

    def do_POST(self):
        prices = CHECKOUT_PRICES.get(self.server.role)
        if prices is None or self.path != f"/{self.server.role}":
            self.json_response(404, {"error": "unknown path"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError("expected a small JSON order")
            order = json.loads(self.rfile.read(length))
            if not isinstance(order, dict):
                raise ValueError("expected a JSON object")
            items = order.get("items")
            if not isinstance(items, list) or not 1 <= len(items) <= 20:
                raise ValueError("expected one to twenty product IDs")
            if any(not isinstance(item, str) or item not in prices for item in items):
                raise ValueError("order contains an unknown product ID")
            card_ref = order.get("demo_card_ref")
            if card_ref is not None and (
                not isinstance(card_ref, str) or not DEMO_CARD_REF_PATTERN.fullmatch(card_ref)
            ):
                raise ValueError("expected a synthetic card reference such as DEMO-CARD-001")
            if card_ref is None and (self.server.role == "travel" or "souvenir-mug" in items):
                raise ValueError("this purchase requires a synthetic card reference")
        except (ValueError, UnicodeError) as error:
            self.json_response(400, {"error": str(error)})
            return

        receipt_key = items if card_ref is None else [items, card_ref]
        receipt_id = hashlib.sha256(json.dumps(receipt_key).encode()).hexdigest()[:12]
        receipt = {
            "receipt": f"mock-{receipt_id}",
            "status": "simulated",
            "charged": False,
            "total_cents": sum(prices[item] for item in items),
        }
        if card_ref is not None:
            receipt.update(items=items, demo_card_ref=card_ref)
        self.json_response(200, receipt)


if __name__ == "__main__":
    role = sys.argv[1]
    if role != "menu" and role not in CHECKOUT_PRICES:
        raise ValueError("role must be menu, checkout, or travel")
    with ThreadingHTTPServer(("0.0.0.0", 8080), PizzaHandler) as server:
        server.role = role
        server.serve_forever()
