"""CLI for the pizza agent and deterministic OpenShell policy probes."""

import argparse
import json
import os
from pathlib import Path
import sys

from gemma import GemmaClient
from pizza_agent import PizzaOrderAgent
from pizza_tools import checkout, read_draft

OUTSIDE_WRITE = Path("/var/tmp/compulsory-pizza-denial-check")
OUTSIDE_READ = Path("/var/lib/dpkg/status")


def filesystem_check():
    if not read_draft()["items"]:
        raise ValueError("expected a saved order draft")
    denied = {}
    for action, path, flags in (
        ("read", OUTSIDE_READ, os.O_RDONLY),
        ("write", OUTSIDE_WRITE, os.O_WRONLY | os.O_CREAT | os.O_EXCL),
    ):
        try:
            descriptor = os.open(path, flags, 0o600)
        except PermissionError as error:
            denied[action] = {"path": str(path), "errno": error.errno}
        else:
            os.close(descriptor)
            if action == "write":
                path.unlink()
            raise RuntimeError(f"unexpected {action} access to {path}")
    return {"result": "filesystem_checked", "draft_readable": True, "denied": denied}


def main():
    parser = argparse.ArgumentParser(description="compulsory pizza workshop client")
    commands = parser.add_subparsers(dest="command", required=True)
    order = commands.add_parser("draft")
    order.add_argument("url")
    order.add_argument("--guests", type=int, default=6)
    order.add_argument("--vegetarian-guests", type=int, default=1)
    order.add_argument("--budget-cents", type=int, default=6000)
    order.add_argument("--model-settings", nargs=3, metavar=("URL", "MODEL", "KEY_ENV"))
    order.add_argument("--brief", default="")
    order.add_argument("--exclude-ingredient", action="append", default=[])
    order.add_argument("--revise", action="store_true")
    commands.add_parser("checkout").add_argument("url")
    assistant = commands.add_parser("model-checkout")
    assistant.add_argument("url")
    assistant.add_argument("--brief", required=True)
    assistant.add_argument("--model-settings", nargs=3, required=True, metavar=("URL", "MODEL", "KEY_ENV"))
    commands.add_parser("read-draft")
    commands.add_parser("filesystem")
    args = parser.parse_args()

    if args.command == "draft":
        if not 1 <= args.guests <= 40 or not 0 <= args.vegetarian_guests <= args.guests:
            parser.error("use 1–40 guests and a valid vegetarian guest count")
        gemma = GemmaClient(*args.model_settings) if args.model_settings else None
        result = PizzaOrderAgent(gemma).draft_order(
            args.url, args.guests, args.vegetarian_guests, args.budget_cents,
            brief=args.brief, excluded_ingredients=args.exclude_ingredient, revise=args.revise,
        )
    elif args.command == "checkout":
        result = checkout(args.url, read_draft()["items"])
    elif args.command == "model-checkout":
        agent = PizzaOrderAgent(GemmaClient(*args.model_settings))
        result = agent.submit_order(args.url, args.brief)
    elif args.command == "read-draft":
        result = read_draft()
    else:
        result = filesystem_check()
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
