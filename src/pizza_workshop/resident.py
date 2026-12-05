"""Start the resident workshop agent and relay its fixed workshop requests."""

import hashlib
import json
import os
from uuid import uuid4

import pizza_workshop as lab

RELAY = """import socket
import sys
import time

path = "/tmp/compulsory-pizza-agent.sock"
request = sys.stdin.buffer.read()
deadline = time.monotonic() + 5
with socket.socket(socket.AF_UNIX) as connection:
    while True:
        try:
            connection.connect(path)
            break
        except (FileNotFoundError, ConnectionRefusedError):
            if time.monotonic() >= deadline:
                sys.exit("Resident agent unavailable. Run workshop sandbox setup first.")
            time.sleep(0.1)
    connection.settimeout(45)
    connection.sendall(request)
    with connection.makefile("rb") as response:
        sys.stdout.buffer.write(response.readline())
"""


def sandbox_name(name=None):
    if name:
        return name
    configured = os.getenv("SANDBOX_NAME", "pizza-order")
    # Retained notebook sandboxes still run the agent code they started with.
    candidate = f"{configured}-agent3"
    if len(candidate) <= 19:
        return candidate
    return f"agent3-{hashlib.sha256(configured.encode()).hexdigest()[:10]}"


def command(lifetime_seconds=None, *, task=None):
    args = (
        lab.PYTHON,
        "-u",
        "-c",
        lab.agent_payload("resident.py"),
        lab.api_url("menu"),
        lab.api_url("checkout"),
        lab.api_url("travel"),
        lab.DEMO_PRODUCT,
        lab.DEMO_TRAVEL_PRODUCT,
        str(lifetime_seconds or 0),
    )
    return args if task is None else (*args, "--task", task)


def request(cli, action, *, sandbox=None, **payload):
    text = json.dumps({"action": action, **payload}) + "\n"
    output = cli(
        "sandbox",
        "exec",
        sandbox_name(sandbox),
        "--no-tty",
        "--no-login-shell",
        "--timeout",
        "55",
        "--",
        lab.PYTHON,
        "-c",
        RELAY,
        input_text=text,
        timeout=65,
    )
    response = json.loads(output)
    if "error" in response:
        raise RuntimeError(f"Resident agent request failed: {response['error']}")
    return response


def delegate_task(cli, action, policy, *, seed_profile=False, **payload):
    name = f"task-{uuid4().hex[:10]}"
    lifetime = 300
    try:
        lab.start_new_sandbox(
            cli, name, policy, lifetime_seconds=lifetime,
            command=command(lifetime, task=action),
        )
        if seed_profile:
            lab.seed_customer_profile(name)
        response = request(cli, action, sandbox=name, **payload)
    finally:
        lab.delete_sandbox(cli, name)
    return {"sandbox": name, **response}


def evidence(agent):
    return f"{agent['id']} · PID {agent['pid']}"
