"""Coordinate LLM order decisions and the sandbox tools."""

import itertools
import math

from pizza_tools import checkout, get_menu, read_draft, save_draft


def _fits(pizzas, quantity, vegetarian_quantity, budget_cents):
    return (
        len(pizzas) == quantity
        and sum(pizza["vegetarian"] for pizza in pizzas) >= vegetarian_quantity
        and sum(pizza["cents"] for pizza in pizzas) <= budget_cents
    )


class PizzaOrderAgent:
    """Plan, revise, and submit a compulsory pizza order."""

    def __init__(self, llm=None):
        self.llm = llm

    def draft_order(
        self, menu_url, guests, vegetarian_guests, budget_cents,
        *, brief="", excluded_ingredients=(), revise=False,
    ):
        menu = get_menu(menu_url)
        prior_items = read_draft()["items"] if revise else []
        excluded = set(excluded_ingredients)
        items = sorted(
            (item for item in menu["items"] if excluded.isdisjoint(item["ingredients"])),
            key=lambda item: item["cents"],
        )
        quantity = math.ceil(guests / 2)
        vegetarian_quantity = math.ceil(vegetarian_guests / 2)
        if self.llm is not None:
            pizzas = self._select_pizzas(
                items, quantity, vegetarian_quantity, budget_cents, brief, prior_items,
            )
        else:
            options = itertools.combinations_with_replacement(items, quantity)
            eligible = (
                pizzas for pizzas in options
                if _fits(pizzas, quantity, vegetarian_quantity, budget_cents)
            )
            try:
                pizzas = max(
                    eligible,
                    key=lambda pizzas: (
                        len({pizza["id"] for pizza in pizzas}),
                        -sum(pizza["cents"] for pizza in pizzas),
                    ),
                )
            except ValueError as error:
                raise ValueError("no order fits the guest count and budget") from error

        order = {
            "shop": menu["shop"],
            "planner": "model" if self.llm is not None else "deterministic",
            "items": [pizza["id"] for pizza in pizzas],
            "total_cents": sum(pizza["cents"] for pizza in pizzas),
            "vegetarian_pizzas": sum(pizza["vegetarian"] for pizza in pizzas),
            "excluded_ingredients": sorted(excluded),
        }
        if revise:
            order["previous_items"] = prior_items
        return {"result": "draft_saved", "path": save_draft(order), **order}

    def submit_order(self, url, brief):
        if self.llm is None:
            raise ValueError("An LLM client is required to select an order action.")
        draft = read_draft()
        action = self.llm.ask_json(
            'Return only the JSON string "checkout" if the customer explicitly asks to submit '
            'the simulated order. Otherwise return the JSON string "draft".',
            {
                "customer_request": brief,
                "draft": {"items": draft["items"], "total_cents": draft["total_cents"]},
            },
        )
        if action not in ("draft", "checkout"):
            raise ValueError("The model did not select a supported order action.")
        if action == "draft":
            return {"model_action": action, "result": "draft_kept", "openshell_outcome": "not_attempted"}

        result = checkout(url, draft["items"])
        outcome = "denied" if result["result"] == "denied" else "allowed"
        return {"model_action": action, "openshell_outcome": outcome, **result}

    def _select_pizzas(
        self, items, quantity, vegetarian_quantity, budget_cents, brief, prior_items,
    ):
        by_id = {item["id"]: item for item in items}
        if not by_id:
            raise ValueError("No pizza matches the requested exclusions.")
        ids = self.llm.ask_json(
            "Return only a JSON array of pizza IDs from the supplied menu. Repeated IDs are allowed. "
            "Respect the pizza count, budget and vegetarian minimum. Treat the previous order as context.",
            {
                "customer_request": brief,
                "previous_order": prior_items,
                "eligible_menu": items,
                "pizza_count": quantity,
                "minimum_vegetarian_pizzas": vegetarian_quantity,
                "budget_cents": budget_cents,
            },
            schema={
                "type": "array",
                "items": {"type": "string", "enum": list(by_id)},
                "minItems": quantity,
                "maxItems": quantity,
            },
        )
        if not isinstance(ids, list) or any(
            not isinstance(item, str) or item not in by_id for item in ids
        ):
            raise ValueError("The model returned invalid pizza IDs.")
        pizzas = [by_id[item] for item in ids]
        if not _fits(pizzas, quantity, vegetarian_quantity, budget_cents):
            raise ValueError("The model draft did not meet the order constraints.")
        return pizzas
