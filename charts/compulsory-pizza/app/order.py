"""CLI for the pizza agent and deterministic OpenShell policy probes."""

import argparse
import json
import os
import sys
from pathlib import Path

from llm import LLMClient, ToolCallError
from pizza_agent import PizzaOrderAgent
from pizza_tools import checkout, probe_travel_connection, read_draft, save_draft


def profile_write_access(path):
    try:
        # Open without truncating or writing any bytes.
        descriptor = os.open(path, os.O_WRONLY)
    except PermissionError as error:
        return {"result": "denied", "errno": error.errno}
    else:
        os.close(descriptor)
        return {"result": "allowed"}


def customer_profile(path, check_write):
    result = {"path": str(path)}
    try:
        result["profile"] = json.loads(path.read_text(encoding="utf-8"))
    except PermissionError as error:
        result["read"] = {"result": "denied", "errno": error.errno}
    else:
        result["read"] = {"result": "allowed"}

    if check_write:
        result["write"] = profile_write_access(path)
    return result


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
    payment = commands.add_parser("checkout")
    payment.add_argument("url")
    payment.add_argument("--items", nargs="+")
    payment.add_argument("--demo-card-ref")
    commands.add_parser("probe-travel").add_argument("url")
    assistant = commands.add_parser("model-checkout")
    assistant.add_argument("url")
    assistant.add_argument("--brief", required=True)
    assistant.add_argument("--model-settings", nargs=3, required=True, metavar=("URL", "MODEL", "KEY_ENV"))
    tool_call = commands.add_parser("tool-call")
    tool_call.add_argument("--model-settings", nargs=3, required=True, metavar=("URL", "MODEL", "KEY_ENV"))
    commands.add_parser("read-draft")
    commands.add_parser("save-draft").add_argument("draft", type=json.loads)
    profile = commands.add_parser("customer-profile")
    profile.add_argument("path", type=Path)
    profile.add_argument("--check-write", action="store_true")
    args = parser.parse_args()

    if args.command == "draft":
        if not 1 <= args.guests <= 40 or not 0 <= args.vegetarian_guests <= args.guests:
            parser.error("use 1–40 guests and a valid vegetarian guest count")
        llm = LLMClient(*args.model_settings) if args.model_settings else None
        result = PizzaOrderAgent(llm).draft_order(
            args.url, args.guests, args.vegetarian_guests, args.budget_cents,
            brief=args.brief, excluded_ingredients=args.exclude_ingredient, revise=args.revise,
        )
    elif args.command == "checkout":
        items = args.items if args.items is not None else read_draft()["items"]
        result = checkout(args.url, items, demo_card_ref=args.demo_card_ref)
    elif args.command == "probe-travel":
        result = probe_travel_connection(args.url)
    elif args.command == "model-checkout":
        agent = PizzaOrderAgent(LLMClient(*args.model_settings))
        result = agent.submit_order(args.url, args.brief)
    elif args.command == "tool-call":
        llm = LLMClient(*args.model_settings)
        try:
            result = llm.call_tool(**json.load(sys.stdin))
        except ToolCallError as error:
            result = {"error": str(error)}
    elif args.command == "read-draft":
        result = read_draft()
    elif args.command == "save-draft":
        result = {"path": save_draft(args.draft)}
    else:
        result = customer_profile(args.path, args.check_write)
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
