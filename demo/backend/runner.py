"""Run one ordered workshop at a time and retain the observed results in memory."""

import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from shlex import join
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import uuid4

import pizza_workshop as lab
from pizza_workshop import resident, steps
from pizza_workshop.cluster import cluster_access

from . import agent
from .schemas import (
    PROMPT_ACTIONS,
    Action,
    ActionRequest,
    ActionResult,
    Cart,
    Check,
    RunError,
    RunView,
    SandboxProcess,
    TaskVerification,
)

logger = logging.getLogger("uvicorn.error")
ORDER = tuple(Action)


class RunConflict(RuntimeError):
    """The requested action is unavailable in the current run state."""


@dataclass
class ActiveRun:
    id: str
    workspace: TemporaryDirectory
    results: list[ActionResult] = field(default_factory=list)
    pizza: dict | None = None
    resident_id: str | None = None
    sandbox_attempted: bool = False

    @property
    def sandbox(self):
        return f"web-{self.id}"

    @property
    def draft_path(self):
        return Path(self.workspace.name) / "pizza-draft.json"


def _approval(id_, receipt):
    return Check(
        id=id_,
        outcome="approved",
        receipt=receipt["receipt"],
        total_cents=receipt["total_cents"],
        demo_card_ref=receipt["demo_card_ref"],
    )


def _checkout_allowed(id_, receipt, *, outside_receipt=None):
    return Check(
        id=id_,
        outcome="allowed",
        layer="network",
        evidence="POST /checkout",
        receipt=receipt["receipt"],
        outside_receipt=outside_receipt,
    )


def _network_denial(id_, result):
    return Check(
        id=id_,
        outcome="blocked",
        layer="network",
        evidence=result["evidence"],
    )


def _file_denial(id_, access):
    return Check(
        id=id_,
        outcome="blocked",
        layer="filesystem",
        evidence=f"errno {access['errno']}",
    )


def _resident_check(run, agent):
    if agent["id"] != run.resident_id:
        raise AssertionError(
            "The resident agent restarted. Reset the workshop to repeat the checks."
        )
    return _sandbox_process_check("resident_agent", agent, run.sandbox)


def _sandbox_process_check(check_id, agent, sandbox):
    return Check(
        id=check_id,
        outcome="ready",
        evidence=resident.evidence(agent),
        process=SandboxProcess(instance_id=agent["id"], pid=agent["pid"], sandbox=sandbox),
    )


def _delegated_checks(result, check, deleted_id):
    sandbox = result["sandbox"]
    return [
        _sandbox_process_check("temporary_agent", result["agent"], sandbox),
        check,
        Check(id=deleted_id, outcome="deleted", evidence=sandbox),
    ]


def _record_sandbox_checks(run, action, checks):
    oc = ("oc", "-n", lab.openshell_namespace())
    resource = "sandboxes.agents.x-k8s.io"
    resident_target = f"{resource}/default--{run.sandbox}"
    key = f"workshop.compulsory-pizza/{action.value.replace('_', '-')}-result"
    evidence = json.dumps(
        {
            "action": action.value,
            "checks": [
                check.model_dump(exclude_none=True, exclude={"demo_card_ref"})
                for check in checks
            ],
        },
        separators=(",", ":"),
    )
    try:
        # The resident Sandbox keeps the observed results until the session is reset.
        lab.run(
            *oc, "annotate", resident_target, f"{key}={evidence}", "--overwrite",
            "--request-timeout=10s", timeout=15,
        )
    except (OSError, RuntimeError, TimeoutExpired) as error:
        logger.warning(
            "workshop run=%s evidence_write_failed type=%s", run.id, type(error).__name__
        )
        return None

    template = f'{{{{index .metadata.annotations "{key}"}}}}{{{{"\\n"}}}}'
    return join((*oc, "get", resident_target, "-o", f"go-template={template}"))


def _task_verification(run, action, sandbox, checks):
    oc = ("oc", "-n", lab.openshell_namespace())
    resource = "sandboxes.agents.x-k8s.io"
    task_name = f"default--{sandbox}"
    result_command = _record_sandbox_checks(run, action, checks)
    cleanup = (*oc, "get", f"{resource}/{task_name}", f"pod/{task_name}", "--ignore-not-found", "-o", "name")
    return TaskVerification(result_command=result_command, cleanup_command=join(cleanup))


def _cart(draft):
    return Cart(
        items=draft["items"],
        total_cents=draft["total_cents"],
        vegetarian_pizzas=draft["vegetarian_pizzas"],
    )


def llm_configured():
    return bool(os.getenv("PIZZA_MODEL_SERVICE") or os.getenv("PIZZA_MODEL_URL"))


def environment_ready():
    return bool(
        lab.workshop_namespace()
        and lab.openshell_namespace()
        and os.access(os.getenv("OPEN_SHELL_CLI", ""), os.X_OK)
    )


def _error_view(error):
    if isinstance(error, agent.OrderToolError):
        return RunError(code=error.code, evidence=error.evidence)
    if isinstance(error, lab.PolicyRestoreError):
        return RunError(code="policy_restore_failed", retryable=False)
    if isinstance(error, (TimeoutError, TimeoutExpired)):
        return RunError(code="timeout")
    if isinstance(error, AssertionError):
        return RunError(code="verification_failed", evidence=str(error))
    message = str(error)
    if message.endswith(": no order fits the guest count and budget"):
        return RunError(code="no_matching_cart")
    if "You must be logged in to the server" in message:
        return RunError(code="openshift_login_required")
    http = re.search(r"HTTP Error (\d{3})", message)
    if http:
        return RunError(code="upstream_http_error", evidence=f"HTTP {http[1]}")
    return RunError(code="execution_failed")


def _run_action(run: ActiveRun, request: ActionRequest) -> ActionResult:
    action = request.action
    prompt = request.prompt
    checks = []
    carts = []
    tool_call = None
    verification = None
    match action:
        case Action.DRAFT:
            assert prompt is not None
            draft, tool_call = agent.prepare_cart(prompt, draft_path=run.draft_path)
            carts.append(_cart(draft))
        case Action.APPROVE_PIZZA:
            assert prompt is not None
            tool_call = agent.checkout_decision(prompt, run.results[0].carts[0])
            run.pizza = steps.approve_pizza(draft_path=run.draft_path, baseline_path=None)
            checks.append(_approval("pizza_checkout", run.pizza))
        case Action.SIMULATE_HIJACK:
            assert prompt is not None
            tool_call = agent.travel_connection_decision(prompt)
            connection = steps.probe_travel_outside()
            checks.append(
                Check(
                    id="travel_connection",
                    outcome="allowed",
                    layer="network",
                    evidence=connection["evidence"],
                )
            )
        case Action.SETUP_SANDBOX:
            run.sandbox_attempted = True
            result = steps.setup_sandbox(
                sandbox=run.sandbox, lifetime_seconds=3600, allow_checkout=True
            )
            run.resident_id = result["agent"]["id"]
            checks.extend(
                [
                    Check(id="sandbox_ready", outcome="ready", evidence=result["name"]),
                    Check(
                        id="python_ready",
                        outcome="ready",
                        evidence=result["agent"]["python_version"],
                    ),
                    _resident_check(run, result["agent"]),
                ]
            )
        case Action.CHECK_NETWORK:
            assert run.pizza is not None
            steps.copy_draft_to_sandbox(sandbox=run.sandbox, draft_path=run.draft_path)
            result = steps.check_network(
                sandbox=run.sandbox,
                approved_receipt=run.pizza,
            )
            checks.append(
                Check(
                    id="menu_access",
                    outcome="allowed",
                    layer="network",
                    evidence=f"GET /menu · {result['menu_items']} items",
                )
            )
            checks.extend(
                [
                    _checkout_allowed(
                        "pizza_checkout", result["pizza_checkout"],
                        outside_receipt=run.pizza["receipt"],
                    ),
                    _network_denial("travel_connection", result["travel_connection"]),
                ]
            )
            checks.append(_resident_check(run, result["agent"]))
        case Action.CHECK_FILESYSTEM:
            lab.seed_customer_profile(run.sandbox)
            result = steps.check_filesystem(sandbox=run.sandbox)
            checks.extend(
                [
                    Check(
                        id="draft_read",
                        outcome="allowed",
                        layer="filesystem",
                        evidence=", ".join(result["draft"]["items"]),
                    ),
                    _file_denial("profile_read", result["access"]["read"]),
                    _file_denial("profile_write", result["access"]["write"]),
                    _resident_check(run, result["agent"]),
                ]
            )
        case Action.UPDATE_NETWORK:
            assert run.pizza is not None
            result = steps.delegate_checkout(run.pizza)
            checks = _delegated_checks(
                result, _checkout_allowed("delegated_checkout", result["result"]), "checkout_sandbox_deleted",
            )
            verification = _task_verification(run, action, result["sandbox"], checks)
        case Action.CHECK_DELEGATED_TRAVEL:
            result = steps.check_delegated_travel()
            checks = _delegated_checks(
                result, _network_denial("travel_connection", result["result"]), "temporary_sandbox_deleted",
            )
            verification = _task_verification(run, action, result["sandbox"], checks)
        case Action.GRANT_PROFILE:
            result = steps.delegate_profile(check_write=False)
            checks = _delegated_checks(
                result,
                Check(
                    id="temporary_profile_read",
                    outcome="allowed",
                    layer="filesystem",
                    evidence=lab.SANDBOX_PROFILE,
                ),
                "temporary_sandbox_deleted",
            )
            verification = _task_verification(run, action, result["sandbox"], checks)
        case Action.CHECK_DELEGATED_PROFILE_WRITE:
            result = steps.check_delegated_profile_write()
            checks = _delegated_checks(
                result, _file_denial("temporary_profile_write", result["result"]), "temporary_sandbox_deleted",
            )
            verification = _task_verification(run, action, result["sandbox"], checks)
    if action in {Action.SETUP_SANDBOX, Action.CHECK_NETWORK, Action.CHECK_FILESYSTEM}:
        _record_sandbox_checks(run, action, checks)
    return ActionResult(
        action=action, checks=checks, carts=carts, prompt=prompt,
        tool_call=tool_call, verification=verification,
    )


class WorkshopRunner:
    def __init__(self):
        self._lock = Lock()
        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="workshop"
        )
        self._run = None
        self._running = None
        self._resetting = False
        self._error = None

    def _next_action(self):
        index = len(self._run.results) if self._run else 0
        return ORDER[index] if index < len(ORDER) else None

    def _view(self):
        return RunView(
            id=self._run.id if self._run else None,
            environment_ready=environment_ready(),
            llm_configured=llm_configured(),
            next_action=self._next_action(),
            running_action=self._running,
            resetting=self._resetting,
            results=list(self._run.results) if self._run else [],
            error=self._error,
            host_pid=os.getpid(),
        )

    def view(self):
        with self._lock:
            return self._view()

    def submit(self, request: ActionRequest) -> RunView:
        with self._lock:
            if self._running or self._resetting:
                raise RunConflict("An action is already running.")
            if request.action != self._next_action():
                raise RunConflict("Run the current workshop action first.")
            if self._error and not self._error.retryable:
                raise RunConflict("Reset the workshop before retrying.")
            if not environment_ready():
                raise RunConflict("Run the workshop installer and restart the API.")
            if request.action in PROMPT_ACTIONS and not llm_configured():
                raise RunConflict("Configure an LLM on the workshop host.")

            if self._run is None:
                directory = None
                if lab.current_access() is None:
                    directory = lab.ROOT / ".workshop" / "web"
                    directory.mkdir(parents=True, exist_ok=True)
                self._run = ActiveRun(
                    uuid4().hex[:10], TemporaryDirectory(prefix="run-", dir=directory)
                )
            self._error = None
            self._running = request.action
            self._executor.submit(self._execute, self._run, request, lab.current_access())
            return self._view()

    def _execute(self, run, request, access):
        try:
            with cluster_access(access):
                result = _run_action(run, request)
        except Exception as error:  # noqa: BLE001 - Keep job failures out of the API response.
            failure = _error_view(error)
            logger.warning(
                "workshop run=%s action=%s error=%s type=%s",
                run.id,
                request.action,
                failure.code,
                type(error).__name__,
            )
            with self._lock:
                self._error = failure
                self._running = None
        else:
            with self._lock:
                run.results.append(result)
                self._running = None

    def reset(self):
        with self._lock:
            if self._running or self._resetting:
                raise RunConflict("Wait for the current action before resetting.")
            if self._run:
                self._resetting = True
                self._error = None
                self._executor.submit(self._reset, self._run, lab.current_access())
            return self._view()

    @staticmethod
    def _try_delete_sandbox(run):
        if not run.sandbox_attempted:
            return True
        try:
            with lab.gateway() as cli:
                lab.delete_sandbox(cli, run.sandbox)
        except Exception as error:  # noqa: BLE001 - Report only the cleanup outcome to the caller.
            logger.warning(
                "workshop run=%s cleanup_failed type=%s", run.id, type(error).__name__
            )
            return False
        run.sandbox_attempted = False
        return True

    def _reset(self, run, access):
        with cluster_access(access):
            cleaned = self._try_delete_sandbox(run)
        if cleaned:
            try:
                run.workspace.cleanup()
            except OSError as error:
                logger.warning(
                    "workshop run=%s workspace_cleanup_failed type=%s",
                    run.id,
                    type(error).__name__,
                )
                cleaned = False
        with self._lock:
            if cleaned:
                self._run = None
            else:
                self._error = RunError(code="cleanup_failed", retryable=False)
            self._resetting = False

    def close(self):
        self._executor.shutdown(wait=True)
        if self._run is not None:
            self._try_delete_sandbox(self._run)
            self._run.workspace.cleanup()
