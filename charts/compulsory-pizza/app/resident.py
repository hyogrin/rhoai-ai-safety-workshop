"""Run the pizza agent as the sandbox's main process."""

import argparse
import json
import os
import platform
import socketserver
import sys
import time
from contextlib import suppress
from pathlib import Path
from uuid import uuid4

from order import customer_profile, profile_write_access
from pizza_tools import (
    checkout,
    get_menu,
    probe_travel_connection,
    read_draft,
    save_draft,
)

SOCKET = Path("/tmp/compulsory-pizza-agent.sock")
PROFILE = Path("/sandbox/customer-profile.json")
MAX_REQUEST = 64 * 1024
DELEGATED_TASKS = (
    "checkout_approved",
    "probe_travel_connection",
    "read_customer_profile",
    "write_customer_profile",
)


class PizzaAgent:
    def __init__(self, menu_url, checkout_url, travel_url, mug, ticket):
        self.menu_url = menu_url
        self.checkout_url = checkout_url
        self.travel_url = travel_url
        self.mug = [mug]
        self.ticket = [ticket]
        self.identity = {
            "id": uuid4().hex[:8],
            "pid": os.getpid(),
            "python_version": f"Python {platform.python_version()}",
        }

    def execute(self, request):
        match request["action"]:
            case "ping":
                return None
            case "save_draft":
                return {"path": save_draft(request["draft"])}
            case "checkout_approved":
                return checkout(
                    self.checkout_url, request["items"], demo_card_ref=request["demo_card_ref"]
                )
            case "probe_travel_connection":
                return probe_travel_connection(self.travel_url)
            case "read_customer_profile":
                return customer_profile(PROFILE, check_write=request.get("check_write", False))
            case "write_customer_profile":
                return profile_write_access(PROFILE)
            case "check_network":
                card = request["demo_card_ref"]
                menu_items = (
                    len(get_menu(self.menu_url)["items"]) if self.menu_url else None
                )
                pizza_checkout = checkout(
                    self.checkout_url, read_draft()["items"], demo_card_ref=card
                )
                if request.get("probe_travel"):
                    return {
                        "menu_items": menu_items,
                        "checkouts": {"pizza": pizza_checkout},
                        "travel_connection": probe_travel_connection(self.travel_url),
                    }
                checkouts = {
                    "pizza": pizza_checkout,
                    "checkout": checkout(
                        self.checkout_url, self.mug, demo_card_ref=card
                    ),
                    "travel": checkout(
                        self.travel_url, self.ticket, demo_card_ref=card
                    ),
                }
                if menu_items is None:
                    return checkouts
                return {"menu_items": menu_items, "checkouts": checkouts}
            case "check_filesystem":
                return {"draft": read_draft(), "access": self.profile(check_write=True)}
            case "check_profile":
                return self.profile(check_write=False)
            case _:
                raise ValueError("Unknown workshop action.")

    @staticmethod
    def profile(*, check_write):
        access = customer_profile(PROFILE, check_write)
        access.pop("profile", None)
        return access


def serve(agent, lifetime, *, task=None):
    task_started = False

    class WorkshopRequest(socketserver.StreamRequestHandler):
        timeout = 45

        def handle(self):
            nonlocal task_started
            line = self.rfile.readline(MAX_REQUEST + 1)
            if not line or len(line) > MAX_REQUEST:
                return
            try:
                request = json.loads(line)
                if task is not None:
                    if task_started or request["action"] != task:
                        raise ValueError("This sandbox runs the delegated task once.")
                    task_started = True
                result = {
                    "result": agent.execute(request),
                    "agent": agent.identity,
                }
            except (KeyError, OSError, TypeError, ValueError) as error:
                result = {"error": str(error)}
            with suppress(BrokenPipeError):
                self.wfile.write(json.dumps(result).encode("utf-8") + b"\n")

    # This socket keeps user input local and leaves network permissions unchanged.
    os.umask(0o077)
    SOCKET.unlink(missing_ok=True)
    deadline = time.monotonic() + lifetime if lifetime else float("inf")
    try:
        with socketserver.UnixStreamServer(str(SOCKET), WorkshopRequest) as server:
            server.timeout = 0.5
            while time.monotonic() < deadline:
                server.handle_request()
    finally:
        SOCKET.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=DELEGATED_TASKS)
    options, args = parser.parse_known_args(sys.argv[1:])
    *agent_args, lifetime = args
    # Saved commands from earlier runs did not include a menu URL.
    if len(agent_args) == 4:
        agent_args.insert(0, None)
    serve(PizzaAgent(*agent_args), int(lifetime), task=options.task)
