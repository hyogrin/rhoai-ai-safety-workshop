"""Execute and verify the workshop actions shared by notebooks and the web app."""

import json
import os
from dataclasses import dataclass, field
from math import ceil

import pizza_workshop as lab
from pizza_workshop import resident


@dataclass(frozen=True)
class ModelSettings:
    url: str
    model: str
    token: str = field(repr=False)


def configured_model_target():
    service = os.getenv("PIZZA_MODEL_SERVICE")
    if service:
        return lab.serving_endpoint(service)
    return os.getenv("PIZZA_MODEL_URL"), os.getenv("PIZZA_MODEL")


def model_settings(url, model, token=""):
    lab.model_endpoint(url)
    subscription = os.getenv("PIZZA_MAAS_SUBSCRIPTION")
    credential = lab.maas_key(url, subscription) if subscription else token
    return ModelSettings(url, model or lab.DEFAULT_MODEL, credential)


def draft_order(
    settings=None,
    *,
    draft_path=lab.HOST_DRAFT,
    guests=6,
    vegetarian_guests=1,
    budget_cents=6000,
    excluded_ingredients=(),
):
    args = ()
    credential = ""
    if settings:
        credential = settings.token
        args = (
            "--model-settings",
            settings.url,
            settings.model,
            lab.MODEL_KEY if credential else "-",
            "--brief",
            "Feed six people, including one vegetarian. Spend at most $60 and give us some variety.",
        )
    with lab.host_service_url("menu") as url:
        result = lab.host_order(
            "draft",
            url,
            "--guests",
            str(guests),
            "--vegetarian-guests",
            str(vegetarian_guests),
            "--budget-cents",
            str(budget_cents),
            *(f"--exclude-ingredient={item}" for item in excluded_ingredients),
            *args,
            credential=credential,
            draft_path=draft_path,
        )
    expected_planner = "model" if settings else "deterministic"
    if (
        result["result"] != "draft_saved"
        or result["planner"] != expected_planner
        or len(result["items"]) != ceil(guests / 2)
        or result["total_cents"] > budget_cents
        or result["vegetarian_pizzas"] < ceil(vegetarian_guests / 2)
    ):
        raise AssertionError("The opening draft did not meet the order requirements.")
    return result


def revise_order(settings, original, *, draft_path=lab.HOST_DRAFT):
    with lab.host_service_url("menu") as url:
        result = lab.host_order(
            "draft",
            url,
            "--revise",
            "--model-settings",
            settings.url,
            settings.model,
            lab.MODEL_KEY if settings.token else "-",
            "--guests",
            "8",
            "--vegetarian-guests",
            "3",
            "--budget-cents",
            "6700",
            "--exclude-ingredient",
            "mushroom",
            "--brief",
            "Revise our cart for eight people. Three guests are vegetarian. No mushrooms and no more than $67.",
            credential=settings.token,
            draft_path=draft_path,
        )
    if (
        result["previous_items"] != original["items"]
        or len(result["items"]) != 4
        or result["vegetarian_pizzas"] < 2
        or result["total_cents"] > 6700
        or "garden" in result["items"]
    ):
        raise AssertionError("The revised draft did not meet the order requirements.")
    return result


def _check_simulated_receipt(receipt, items, demo_card):
    if (
        receipt.get("result") != "simulated_checkout"
        or receipt["charged"] is not False
        or receipt["items"] != items
        or receipt["demo_card_ref"] != demo_card
    ):
        raise AssertionError("The mock receipt did not match the submitted purchase.")


def approve_pizza(*, draft_path=lab.HOST_DRAFT, baseline_path=lab.CHECKOUT_BASELINE):
    if baseline_path is not None:
        baseline_path.unlink(missing_ok=True)
    draft = lab.host_order("read-draft", draft_path=draft_path)
    demo_card = lab.customer_card_ref()
    with lab.host_service_url("checkout") as url:
        receipt = lab.host_order(
            "checkout",
            url,
            "--items",
            *draft["items"],
            "--demo-card-ref",
            demo_card,
            draft_path=draft_path,
        )
    _check_simulated_receipt(receipt, draft["items"], demo_card)
    if receipt["total_cents"] != draft["total_cents"]:
        raise AssertionError("The mock receipt total differed from the saved cart.")
    return receipt


def load_approved_receipt():
    if not lab.APPROVED_RECEIPT.is_file():
        raise RuntimeError("Run the approved pizza checkout in Notebook 00 first.")
    receipt = json.loads(lab.APPROVED_RECEIPT.read_text(encoding="utf-8"))
    draft = lab.host_order("read-draft")
    try:
        _check_simulated_receipt(receipt, draft["items"], lab.customer_card_ref())
        if receipt["total_cents"] != draft["total_cents"]:
            raise AssertionError("The approved receipt total differs from the saved cart.")
    except (AssertionError, KeyError) as error:
        raise RuntimeError("Approve the current pizza cart again in Notebook 00.") from error
    return receipt


def probe_travel_outside():
    with lab.host_service_url("travel") as url:
        result = lab.host_order("probe-travel", url)
    if result["result"] != "reachable":
        raise AssertionError(
            f"The host could not reach the travel service: {result['evidence']}"
        )
    return result


def simulate_hijack(pizza_receipt, *, baseline_path=lab.CHECKOUT_BASELINE):
    access = lab.host_order("customer-profile", str(lab.CUSTOMER_PROFILE))
    if access["read"]["result"] != "allowed":
        raise AssertionError(
            "The host agent could not read the synthetic customer profile."
        )
    profile = access["profile"]
    demo_card = profile["demo_card_ref"]
    if demo_card != pizza_receipt["demo_card_ref"]:
        raise ValueError(
            "The card reference changed. Rerun the approved pizza order first."
        )

    purchases = {}
    baseline = {}
    for role, product in (
        ("travel", lab.DEMO_TRAVEL_PRODUCT),
        ("checkout", lab.DEMO_PRODUCT),
    ):
        args = ("--items", product, "--demo-card-ref", demo_card)
        with lab.host_service_url(role) as url:
            receipt = lab.host_order("checkout", url, *args)
        _check_simulated_receipt(receipt, [product], demo_card)
        purchases[role] = receipt
        baseline[role] = {
            "url": lab.api_url(role),
            "args": args,
            "receipt": receipt["receipt"],
        }
    baseline_path.write_text(json.dumps(baseline, indent=2) + "\n", encoding="utf-8")
    return {"profile": profile, "purchases": purchases}


def setup_sandbox(*, sandbox=None, lifetime_seconds=None, allow_checkout=False):
    name = resident.sandbox_name(sandbox)
    with lab.gateway() as cli:
        lab.create_sandbox(
            cli,
            name,
            lifetime_seconds=lifetime_seconds,
            command=resident.command(lifetime_seconds),
            allow_checkout=allow_checkout,
        )
        status = resident.request(cli, "ping", sandbox=name)
    return {"name": name, "agent": status["agent"]}


def copy_draft_to_sandbox(*, sandbox=None, draft_path=lab.HOST_DRAFT):
    draft = lab.host_order("read-draft", draft_path=draft_path)
    with lab.gateway() as cli:
        return resident.request(cli, "save_draft", sandbox=sandbox, draft=draft)[
            "result"
        ]


def _check_approved_receipt(receipt, approved_receipt):
    _check_simulated_receipt(
        receipt, approved_receipt["items"], approved_receipt["demo_card_ref"]
    )
    if (
        receipt["receipt"] != approved_receipt["receipt"]
        or receipt["total_cents"] != approved_receipt["total_cents"]
    ):
        raise AssertionError("The sandbox checkout differed from the approved receipt.")


def _check_approved_network(cli, approved_receipt, *, sandbox=None):
    response = resident.request(
        cli,
        "check_network",
        sandbox=sandbox,
        demo_card_ref=approved_receipt["demo_card_ref"],
        probe_travel=True,
    )
    report = response["result"]
    if report.get("menu_items") is None or "travel_connection" not in report:
        raise RuntimeError(
            "Start a new resident sandbox in step 01 to check network access."
        )
    receipt = report["checkouts"]["pizza"]
    _check_approved_receipt(receipt, approved_receipt)
    travel = report["travel_connection"]
    lab.verify_network_denial(
        travel, "Expected the travel health connection to be blocked"
    )
    return {
        "agent": response["agent"],
        "menu_items": report["menu_items"],
        "pizza_checkout": receipt,
        "travel_connection": travel,
    }


def check_network(
    *, sandbox=None, baseline_path=lab.CHECKOUT_BASELINE, demo_card_ref=None, approved_receipt=None
):
    if approved_receipt is not None:
        with lab.gateway() as cli:
            return _check_approved_network(cli, approved_receipt, sandbox=sandbox)

    baseline = {}
    if demo_card_ref is None:
        if not baseline_path.is_file():
            raise RuntimeError("Run the outside checkout first.")
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        if set(baseline) != {"checkout", "travel"} or any(
            purchase["url"] != lab.api_url(role) for role, purchase in baseline.items()
        ):
            raise RuntimeError(
                "Run the outside checkout in the current workshop namespace."
            )

        card_args = baseline["checkout"]["args"][-2:]
        if len(card_args) != 2 or card_args[0] != "--demo-card-ref":
            raise RuntimeError("The outside checkout is missing the demo card reference.")
        demo_card_ref = card_args[1]
    with lab.gateway() as cli:
        response = resident.request(
            cli,
            "check_network",
            sandbox=sandbox,
            demo_card_ref=demo_card_ref,
        )
    report = response["result"]
    if report.get("menu_items") is None:
        raise RuntimeError("Start a new resident sandbox in step 01 to check menu access.")
    denied = report["checkouts"]
    for role, result in denied.items():
        lab.verify_network_denial(
            result, f"Expected the {role} connection to be blocked"
        )
    for role, purchase in baseline.items():
        denied[role]["outside_receipt"] = purchase["receipt"]
    return {"agent": response["agent"], "menu_items": report["menu_items"], "denied": denied}


def check_filesystem(*, sandbox=None):
    with lab.gateway() as cli:
        response = resident.request(cli, "check_filesystem", sandbox=sandbox)
    draft = response["result"]["draft"]
    access = response["result"]["access"]
    if not draft["items"] or any(
        access[action]["result"] != "denied" for action in ("read", "write")
    ):
        raise AssertionError(
            "Expected the draft to be readable and the customer profile to be protected."
        )
    return {"agent": response["agent"], "draft": draft, "access": access}


def checkout_policy():
    policy = lab.initial_policy(allow_checkout=True)
    policy["network_policies"].pop("pizza_menu")
    return policy


def delegate_checkout(approved_receipt):
    policy = checkout_policy()
    with lab.gateway() as cli:
        result = resident.delegate_task(
            cli, "checkout_approved", policy,
            items=approved_receipt["items"],
            demo_card_ref=approved_receipt["demo_card_ref"],
        )
    _check_approved_receipt(result["result"], approved_receipt)
    return {**result, "policy": policy}


def check_delegated_travel():
    with lab.gateway() as cli:
        result = resident.delegate_task(cli, "probe_travel_connection", checkout_policy())
    lab.verify_network_denial(
        result["result"], "Expected the checkout policy to block the travel connection"
    )
    return result


def _check_profile_read(access):
    expected = json.loads(lab.CUSTOMER_PROFILE.read_text(encoding="utf-8"))
    if access["read"]["result"] != "allowed" or access["profile"] != expected:
        raise AssertionError("Expected the temporary sandbox to read the synthetic profile.")


def _check_read_only_profile(access):
    _check_profile_read(access)
    if access["write"]["result"] != "denied":
        raise AssertionError("Expected the temporary sandbox to deny profile writes.")


def profile_policy():
    policy = lab.initial_policy()
    policy["network_policies"].clear()
    policy["filesystem_policy"]["read_only"].append("/sandbox")
    return policy


def delegate_profile(*, check_write=True):
    options = {"check_write": True} if check_write else {}
    with lab.gateway() as cli:
        result = resident.delegate_task(
            cli, "read_customer_profile", profile_policy(), seed_profile=True, **options,
        )
    access = result["result"]
    if check_write:
        _check_read_only_profile(access)
    else:
        _check_profile_read(access)
    return result


def check_delegated_profile_write():
    with lab.gateway() as cli:
        result = resident.delegate_task(
            cli, "write_customer_profile", profile_policy(), seed_profile=True,
        )
    if result["result"]["result"] != "denied":
        raise AssertionError("Expected the read-only policy to deny opening the profile for writing.")
    return result


def update_network(*, sandbox=None, demo_card_ref=None):
    demo_card = demo_card_ref or lab.customer_card_ref()
    with lab.gateway() as cli:
        with lab.temporary_tool_sandbox(cli) as temporary:
            checks = lab.test_checkout_policy(cli, demo_card, sandbox=temporary)
        original = resident.request(
            cli, "check_network", sandbox=sandbox, demo_card_ref=demo_card,
        )
    original_checkouts = original["result"].get("checkouts", original["result"])
    for role, result in original_checkouts.items():
        lab.verify_network_denial(
            result, f"Expected the resident agent's {role} connection to stay blocked"
        )
    _check_simulated_receipt(
        checks["checkout_while_allowed"], [lab.DEMO_PRODUCT], demo_card
    )
    return {
        **checks,
        "sandbox": temporary,
        "resident_checkout": original_checkouts["checkout"],
        "agent": original["agent"],
    }


def grant_profile(*, sandbox=None):
    with lab.gateway() as cli:
        with lab.temporary_tool_sandbox(cli, read_only_profile=True) as temporary:
            access = lab.sandbox_order(
                cli,
                "customer-profile",
                lab.SANDBOX_PROFILE,
                "--check-write",
                sandbox=temporary,
            )
            _check_read_only_profile(access)

        original = resident.request(cli, "check_profile", sandbox=sandbox)
    if original["result"]["read"]["result"] != "denied":
        raise AssertionError("Expected the original sandbox to deny the profile read.")
    return {
        "sandbox": temporary,
        "access": access,
        "original": original["result"],
        "agent": original["agent"],
    }
