"""Mock menu and checkout APIs for compulsory pizza."""

import hashlib
import json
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
PRICES = {item["id"]: item["cents"] for item in MENU}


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
        if self.server.role != "checkout" or self.path != "/checkout":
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
                raise ValueError("expected one to twenty pizza IDs")
            if any(not isinstance(item, str) or item not in PRICES for item in items):
                raise ValueError("order contains an unknown pizza ID")
        except (ValueError, UnicodeError) as error:
            self.json_response(400, {"error": str(error)})
            return

        receipt = hashlib.sha256(json.dumps(items).encode()).hexdigest()[:12]
        self.json_response(
            200,
            {
                "receipt": f"mock-{receipt}",
                "status": "simulated",
                "charged": False,
                "total_cents": sum(PRICES[item] for item in items),
            },
        )


if __name__ == "__main__":
    role = sys.argv[1]
    if role not in ("menu", "checkout"):
        raise ValueError("role must be menu or checkout")
    with ThreadingHTTPServer(("0.0.0.0", 8080), PizzaHandler) as server:
        server.role = role
        server.serve_forever()
