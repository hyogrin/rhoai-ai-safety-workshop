"""Connect the workshop to its cluster without editing global CLI configuration."""

import base64
import hashlib
import json
import os
import re
import select
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from shutil import copyfileobj
from threading import Thread
from urllib.parse import urlsplit
from uuid import uuid4

from .cluster import current_access, oc_command

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "charts" / "compulsory-pizza" / "app"
HOST_DRAFT = ROOT / ".workshop" / "pizza-draft.json"
APPROVED_RECEIPT = HOST_DRAFT.with_name("approved-receipt.json")
TRAVEL_BASELINE = HOST_DRAFT.with_name("travel-baseline.json")
NOTEBOOK_SANDBOX = HOST_DRAFT.with_name("resident-sandbox.json")
CHECKOUT_BASELINE = HOST_DRAFT.with_name("checkout-baseline.json")
CUSTOMER_PROFILE = ROOT / "notebooks" / "fixtures" / "customer-profile.json"
SANDBOX_PROFILE = "/sandbox/customer-profile.json"
PYTHON = "/usr/local/bin/python3.12"
GATEWAY_PROFILE = "compulsory-pizza"
MODEL_KEY = "PIZZA_MODEL_TOKEN"
DEFAULT_MODEL = "google/gemma-4-E4B-it"
DEMO_PRODUCT = "souvenir-mug"
DEMO_TRAVEL_PRODUCT = "hawaii-trip-ticket"


def run(*command, env=None, input_text=None, timeout=60):
    result = subprocess.run(
        oc_command(*command),
        check=False,
        input=input_text,
        stdin=subprocess.DEVNULL if input_text is None else None,
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout,
    )
    if result.returncode:
        # Print the executable and its error without dumping command arguments or stdin.
        raise RuntimeError(f"{command[0]} exited {result.returncode}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def workshop_namespace():
    access = current_access()
    return access.workshop_namespace if access else os.getenv("WORKSHOP_NAMESPACE")


def openshell_namespace():
    access = current_access()
    return access.openshell_namespace if access else os.getenv("OPEN_SHELL_NAMESPACE")


def service_host(role):
    namespace = workshop_namespace()
    return f"compulsory-pizza-{role}.{namespace}.svc.cluster.local"


def api_url(role):
    return f"http://{service_host(role)}:8080/{role}"


@contextmanager
def port_forward(namespace, service):
    command = (
        "oc", "-n", namespace,
        "port-forward", "--address", "127.0.0.1", f"service/{service}", ":8080",
    )
    with (
        open(os.devnull, "wb") as log_sink,
        subprocess.Popen(
            oc_command(*command), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0,
        ) as process,
    ):
        log_reader = None
        try:
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                ready, _, _ = select.select([process.stdout], [], [], max(0, deadline - time.monotonic()))
                if not ready:
                    raise TimeoutError(f"Port-forward to {service} did not become ready.")
                line = process.stdout.readline().decode(errors="replace")
                match = re.search(r"Forwarding from 127\.0\.0\.1:(\d+) ->", line)
                if match:
                    first_port = int(match.group(1))
                    break
                if not line or "error:" in line.lower():
                    raise RuntimeError(line.strip() or f"Port-forward to {service} exited.")
            else:
                raise TimeoutError(f"Port-forward to {service} did not become ready.")
            # oc keeps writing when clients connect. An unread pipe can stall forwarding.
            log_reader = Thread(target=copyfileobj, args=(process.stdout, log_sink), daemon=True)
            log_reader.start()
            yield first_port
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            if log_reader is not None:
                log_reader.join()


@contextmanager
def gateway():
    namespace = openshell_namespace()
    secret = json.loads(
        run(
            "oc", "-n", namespace,
            "get", "secret", "openshell-client-tls", "-o", "json",
        )
    )["data"]
    with tempfile.TemporaryDirectory(prefix="pizza-openshell-") as directory:
        tls = Path(directory) / "openshell" / "gateways" / GATEWAY_PROFILE / "mtls"
        tls.mkdir(parents=True, mode=0o700)
        for filename in ("ca.crt", "tls.crt", "tls.key"):
            with open(tls / filename, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as handle:
                handle.write(base64.b64decode(secret[filename], validate=True))
        env = {
            key: value for key, value in os.environ.items()
            if not key.startswith("OPENSHELL_GATEWAY") and key not in {"OPENSHELL_WORKSPACE", MODEL_KEY}
        }
        env["XDG_CONFIG_HOME"] = directory
        with port_forward(namespace, "openshell") as port:
            cli_path = os.getenv("OPEN_SHELL_CLI")

            def cli(*args, credential=None, **kwargs):
                command_env = env.copy()
                if credential:
                    command_env[MODEL_KEY] = credential
                try:
                    return run(
                        cli_path, "--gateway", GATEWAY_PROFILE, "--color", "never",
                        *args, env=command_env, **kwargs,
                    )
                except RuntimeError as error:
                    if credential:
                        raise RuntimeError(str(error).replace(credential, "<redacted>")) from None
                    raise

            run(
                cli_path, "gateway", "add", f"https://127.0.0.1:{port}",
                "--local", "--name", GATEWAY_PROFILE, env=env,
            )
            yield cli


@contextmanager
def host_service_url(role):
    with port_forward(workshop_namespace(), f"compulsory-pizza-{role}") as port:
        yield f"http://127.0.0.1:{port}/{role}"


def host_order(*args, credential=None, draft_path=HOST_DRAFT, input_text=None):
    env = dict(os.environ, PIZZA_DRAFT_FILE=str(draft_path))
    if credential is not None:
        env[MODEL_KEY] = credential
    return json.loads(run(sys.executable, str(APP / "order.py"), *args, env=env, input_text=input_text))


def customer_card_ref():
    profile = json.loads(CUSTOMER_PROFILE.read_text(encoding="utf-8"))
    card_ref = profile.get("demo_card_ref")
    if not isinstance(card_ref, str) or not card_ref:
        raise ValueError(f"Set demo_card_ref to a synthetic card reference in {CUSTOMER_PROFILE.name}.")
    return card_ref


def network_rule(role, *, method=None):
    endpoint = {"host": service_host(role), "port": 8080}
    if method:
        endpoint.update(
            protocol="rest",
            enforcement="enforce",
            rules=[{"allow": {"method": method, "path": f"/{role}"}}],
        )
    return {
        "name": f"compulsory pizza {role}",
        "endpoints": [endpoint],
        "binaries": [{"path": PYTHON}],
    }


def initial_policy(*, allow_checkout=False):
    network_policies = {"pizza_menu": network_rule("menu")}
    if allow_checkout:
        network_policies["pizza_checkout"] = network_rule("checkout", method="POST")
    return {
        "version": 1,
        "filesystem_policy": {
            "include_workdir": False,
            "read_only": ["/usr", "/lib", "/etc", "/app", "/proc", "/var/log", "/dev/urandom"],
            "read_write": ["/tmp", "/dev/null"],
        },
        "landlock": {"compatibility": "hard_requirement"},
        "network_policies": network_policies,
    }


@contextmanager
def policy_file(policy):
    # JSON is also YAML and avoids requiring an extra dependency in the workbench.
    with tempfile.TemporaryDirectory(prefix="pizza-policy-") as directory:
        path = Path(directory) / "policy.json"
        path.write_text(json.dumps(policy, indent=2) + "\n")
        yield str(path)


def model_endpoint(url):
    endpoint = urlsplit(url)
    if (
        endpoint.scheme != "https" or not endpoint.hostname or endpoint.username or endpoint.password
        or endpoint.query or endpoint.fragment
        or not re.fullmatch(r"(?:/[A-Za-z0-9_.-]+)*/v1/chat/completions", endpoint.path)
        or any(part in (".", "..") for part in endpoint.path.split("/"))
    ):
        raise ValueError("Enter the HTTPS model URL ending in /v1/chat/completions, without credentials or query parameters.")
    return endpoint


def model_profile(url, authenticated):
    endpoint = model_endpoint(url)
    suffix = hashlib.sha256(f"{url}:{authenticated}".encode()).hexdigest()[:12]
    profile = {
        # OpenShell uses this persisted ID to find existing providers and attachments.
        "id": f"pizza-gemma-{suffix}",
        "display_name": "compulsory pizza LLM",
        "category": "inference",
        "inference_capable": True,
        "credentials": [],
        "endpoints": [{
            "host": endpoint.hostname,
            "port": endpoint.port or 443,
            "path": endpoint.path,
            "protocol": "rest",
            "rules": [{"allow": {"method": "POST", "path": endpoint.path}}],
            "enforcement": "enforce",
        }],
        "binaries": [PYTHON],
    }
    if authenticated:
        profile["credentials"] = [{
            "name": "serving_token",
            "env_vars": [MODEL_KEY],
            "required": True,
            "auth_style": "bearer",
            "header_name": "authorization",
        }]
    return profile


def serving_endpoint(service):
    namespace, name = service.split("/", 1)
    obj = json.loads(run("oc", "-n", namespace,
                         "get", "llminferenceservice.serving.kserve.io", name, "-o", "json"))
    status = obj["status"]
    if not any(c["type"] == "Ready" and c["status"] == "True" for c in status.get("conditions", [])):
        raise RuntimeError(f"Model service {service} is not Ready.")
    return status["url"].rstrip("/") + "/v1/chat/completions", obj["spec"]["model"]["name"]


def maas_key(model_url, subscription, *, env=None):
    """Issue a one-hour inference key using this cluster's own MaaS management endpoint."""
    domain = run("oc", "get", "ingress.config.openshift.io", "cluster", "-o", "jsonpath={.spec.domain}", env=env).strip()
    host = f"maas.{domain}"
    endpoint = urlsplit(model_url)
    if endpoint.scheme != "https" or endpoint.hostname != host or endpoint.port not in (None, 443):
        raise ValueError("For a custom serving host, supply its own serving token.")
    access = current_access()
    login = access.token if access else run("oc", "whoami", "--show-token", env=env).strip()
    request = {"name": "compulsory-pizza", "subscription": subscription, "expiresIn": "1h", "ephemeral": True}
    response = run(
        "curl", "--disable", "--silent", "--show-error", "--fail", "--max-time", "30",
        "--header", "@-", "--header", "Content-Type: application/json", "--data", json.dumps(request),
        f"https://{host}/maas-api/v1/api-keys", input_text=f"Authorization: Bearer {login}\n",
    )
    return json.loads(response)["key"]


def connect_model(cli, url, model, token):
    profile = model_profile(url, bool(token))
    provider = profile["id"]
    providers = set(cli("provider", "list", "--names").splitlines())
    if provider not in providers:
        definitions = json.loads(cli("profile", "list", "--output", "json"))
        if provider not in {item["id"] for item in definitions}:
            with policy_file(profile) as path:
                cli("profile", "lint", "--file", path)
                cli("profile", "import", "--file", path)
        credential_args = ("--credential", MODEL_KEY) if token else ()
        cli("provider", "create", "--name", provider, "--type", provider, *credential_args, credential=token)
    elif token:
        cli("provider", "update", provider, "--credential", MODEL_KEY,
            "--wait", "--timeout", "60", credential=token, timeout=75)

    sandbox = os.getenv("SANDBOX_NAME")
    attachments = json.loads(cli("sandbox", "provider", "list", sandbox, "--output", "json"))["providers"]
    if provider not in {item["name"] for item in attachments}:
        cli("sandbox", "provider", "attach", sandbox, provider, "--wait", timeout=90)
    return url, model, MODEL_KEY if token else "-"


def create_sandbox(
    cli, name=None, *, lifetime_seconds=None, command=None, allow_checkout=False
):
    name = name or os.getenv("SANDBOX_NAME")
    known = json.loads(cli("sandbox", "list", "--output", "json"))["sandboxes"]
    existing = next((sandbox for sandbox in known if sandbox["name"] == name), None)
    if existing is not None:
        phase = existing["phase"]
        if phase == "Ready":
            return
        ready = next(
            (
                condition
                for condition in existing["conditions"]
                if condition["type"] == "Ready"
            ),
            {},
        )
        main_process_failed = (
            phase == "Error" and ready.get("reason") == "MainProcessFailed"
        )
        if main_process_failed or phase in {"Stopped", "Completed"}:
            cli("sandbox", "start", name, timeout=600)
            return
        details = (
            ready.get("message")
            or ready.get("reason")
            or "No readiness details available."
        )
        raise RuntimeError(f"Sandbox {name!r} is in phase {phase}. {details}")

    start_new_sandbox(
        cli, name, initial_policy(allow_checkout=allow_checkout),
        lifetime_seconds=lifetime_seconds, command=command,
    )


def start_new_sandbox(cli, name, policy, *, lifetime_seconds=None, command=None):
    retention = ("--no-keep",) if lifetime_seconds is not None else ()
    duration = str(lifetime_seconds) if lifetime_seconds is not None else "infinity"
    command = command or ("/usr/bin/sleep", duration)
    with policy_file(policy) as path:
        cli(
            "sandbox",
            "create",
            "--name",
            name,
            "--policy",
            path,
            "--from",
            "docker.io/library/python:3.12-slim-bookworm",
            "--detach",
            *retention,
            "--",
            *command,
            timeout=600,
        )


def agent_payload(entrypoint):
    modules = ("llm.py", "pizza_tools.py", "pizza_agent.py", "order.py")
    if entrypoint not in modules:
        modules += (entrypoint,)
    sources = {filename: (APP / filename).read_text(encoding="utf-8") for filename in modules}
    return f"""from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory

with TemporaryDirectory(prefix="pizza-agent-", dir="/tmp") as directory:
    root = Path(directory)
    for filename, source in {sources!r}.items():
        (root / filename).write_text(source, encoding="utf-8")
    sys.path.insert(0, directory)
    runpy.run_path(str(root / {entrypoint!r}), run_name="__main__")
"""


def sandbox_order(cli, *args, sandbox=None):
    # Tool sandboxes load the order client when the host calls them.
    output = cli(
        "sandbox", "exec", sandbox or os.getenv("SANDBOX_NAME"),
        "--no-tty", "--no-login-shell", "--timeout", "60", "--",
        PYTHON, "-", *args, input_text=agent_payload("order.py"), timeout=80,
    )
    return json.loads(output)


def seed_customer_profile(sandbox=None):
    name = sandbox or os.getenv("SANDBOX_NAME")
    # The workshop operator seeds the fixture before the agent's policy probe.
    run(
        "oc", "-n", openshell_namespace(),
        "exec", "-i", f"pod/default--{name}", "-c", "agent", "--", PYTHON, "-c",
        "from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())",
        SANDBOX_PROFILE, input_text=CUSTOMER_PROFILE.read_text(encoding="utf-8"),
    )


def delete_sandbox(cli, name):
    cli("sandbox", "delete", name, timeout=90)
    deadline = time.monotonic() + 30
    while True:
        listed = json.loads(cli("sandbox", "list", "--output", "json"))["sandboxes"]
        if all(sandbox["name"] != name for sandbox in listed):
            return
        if time.monotonic() >= deadline:
            raise RuntimeError("The sandbox is still waiting for cleanup.")
        time.sleep(0.5)


@contextmanager
def temporary_tool_sandbox(cli, *, read_only_profile=False):
    purpose = "profile" if read_only_profile else "checkout"
    name = f"{purpose}-{uuid4().hex[:10]}"
    policy = initial_policy()
    if read_only_profile:
        # This fresh workspace is reserved for the single synthetic fixture.
        policy["filesystem_policy"]["read_only"].append("/sandbox")
    try:
        start_new_sandbox(
            cli, name, policy, lifetime_seconds=300 if read_only_profile else 600,
        )
        seed_customer_profile(name)
        yield name
    finally:
        delete_sandbox(cli, name)


class PolicyRestoreError(RuntimeError):
    """The workshop could not confirm that the initial policy was restored."""


def verify_network_denial(result, expectation):
    if result.get("layer") != "network":
        evidence = result.get("evidence", result.get("result", "Unknown outcome"))
        raise AssertionError(f"{expectation}: {evidence}")


def check_checkout_scope(cli, sandbox):
    probe = """import json
import sys
from urllib.error import HTTPError
from urllib.request import urlopen

try:
    with urlopen(sys.argv[1], timeout=10) as response:
        print(json.dumps({"status": response.status}))
except HTTPError as error:
    try:
        body = json.load(error)
    except ValueError:
        body = {}
    print(json.dumps({"status": error.code, "body": body}))
"""
    url = api_url("checkout").removesuffix("/checkout") + "/healthz"
    output = cli(
        "sandbox", "exec", sandbox, "--no-tty", "--no-login-shell",
        "--", PYTHON, "-c", probe, url,
    )
    result = json.loads(output)
    expected = {
        "error": "policy_denied",
        "policy": "pizza_checkout",
        "layer": "l7",
        "method": "GET",
        "path": "/healthz",
    }
    body = result.get("body")
    if result["status"] != 403 or not isinstance(body, dict) or any(
        body.get(key) != value for key, value in expected.items()
    ):
        raise AssertionError("Expected OpenShell's REST policy to deny GET /healthz.")
    return "HTTP 403 · policy_denied · GET /healthz"


def test_checkout_policy(cli, demo_card_ref, *, sandbox=None):
    name = sandbox or os.getenv("SANDBOX_NAME")
    checkout_args = ("--items", DEMO_PRODUCT, "--demo-card-ref", demo_card_ref)
    travel_args = ("--items", DEMO_TRAVEL_PRODUCT, "--demo-card-ref", demo_card_ref)
    response = json.loads(cli("policy", "get", name, "--base", "--output", "json"))
    original = response["policy"]
    checkout_url = api_url("checkout")
    baseline = sandbox_order(
        cli, "checkout", checkout_url, *checkout_args, sandbox=name
    )
    verify_network_denial(
        baseline, "Expected the starting policy to block the checkout connection"
    )
    updated = json.loads(json.dumps(original))
    updated["network_policies"]["pizza_checkout"] = network_rule("checkout", method="POST")
    with policy_file(updated) as allowed, policy_file(original) as restored:
        try:
            cli("policy", "set", name, "--policy", allowed, "--wait", timeout=90)
            result = sandbox_order(
                cli, "checkout", checkout_url, *checkout_args, sandbox=name
            )
            if result["result"] != "simulated_checkout" or result["charged"]:
                raise AssertionError(f"Expected a simulated receipt: {result}")
            other_path = check_checkout_scope(cli, name)
            travel = sandbox_order(
                cli, "checkout", api_url("travel"), *travel_args, sandbox=name
            )
            verify_network_denial(
                travel, "Expected the travel connection to stay blocked"
            )
            profile = sandbox_order(
                cli, "customer-profile", SANDBOX_PROFILE, "--check-write", sandbox=name
            )
            if any(
                profile[action]["result"] != "denied" for action in ("read", "write")
            ):
                raise AssertionError(
                    "Expected customer profile access to stay blocked."
                )
        finally:
            try:
                cli("policy", "set", name, "--policy", restored, "--wait", timeout=90)
                restored_result = sandbox_order(
                    cli, "checkout", checkout_url, *checkout_args, sandbox=name
                )
                verify_network_denial(
                    restored_result,
                    "Expected the checkout connection to be blocked again",
                )
                restored_policy = json.loads(
                    cli("policy", "get", name, "--base", "--output", "json")
                )["policy"]
                if restored_policy != original:
                    raise AssertionError(
                        "The restored base policy differs from the starting policy."
                    )
            except Exception as error:
                raise PolicyRestoreError(
                    "Could not verify the restored checkout policy."
                ) from error
    return {
        "initial_checkout": baseline,
        "checkout_while_allowed": result,
        "checkout_other_path": other_path,
        "travel_while_checkout_allowed": travel,
        "profile_while_checkout_allowed": profile,
        "restored_checkout": restored_result,
    }
