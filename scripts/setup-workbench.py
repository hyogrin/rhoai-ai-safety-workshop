"""Verify the workshop connections and configure the current Workbench checkout."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from dotenv import dotenv_values

from pizza_workshop import maas_key
from pizza_workshop.guardrails import (
    BASELINE_CONFIG,
    CHAT_MAX_TOKENS,
    FEW_SHOT_CONFIG,
    NEMOTRON_CONFIG,
    SAFETY_MODEL,
    NoRedirects,
    chat_message,
    https_url,
)


def probe_connections(demo_url, pizza_url, pizza_model, model_key, guardrails_route, guardrails_model, token):
    opener = build_opener(NoRedirects())
    try:
        with opener.open(f"{demo_url.rstrip('/')}/api/v1/workshop/run", timeout=20):
            pass
    except HTTPError as error:
        if error.code != 401:
            raise RuntimeError(f"The demo health check returned HTTP {error.code}.") from None
    else:
        raise RuntimeError("The demo did not request OpenShift sign-in.")
    print("Demo app: OpenShift sign-in ready.")

    requests = [(pizza_url, pizza_model, model_key, None)]
    if guardrails_route:
        requests.extend(
            (f"{guardrails_route.rstrip('/')}/v1/chat/completions", guardrails_model, token, config)
            for config in (BASELINE_CONFIG, NEMOTRON_CONFIG, FEW_SHOT_CONFIG)
        )
    for url, model, key, config in requests:
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": "Reply with hello."}],
            "max_tokens": CHAT_MAX_TOKENS,
            "temperature": 0,
        }
        if config:
            payload["guardrails"] = {"config_id": config}
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        request = Request(url, data=json.dumps(payload).encode(), headers=headers)
        label = config or "Pizza model"
        try:
            with opener.open(request, timeout=90) as response:
                chat_message(json.load(response))
        except HTTPError as error:
            raise RuntimeError(f"{label} connection check returned HTTP {error.code}.") from None
        except (URLError, TimeoutError, ValueError, KeyError, TypeError):
            raise RuntimeError(f"{label} did not return a chat response.") from None
        print(f"{label}: connection ready.")


def configure(api, ca, username, pizza_namespace, openshell_namespace, demo_url, pizza_url, pizza_model,
              model_auth, guardrails_route, guardrails_model, safety_model="", maas_subscription=""):
    token, model_key = sys.stdin.readline().rstrip("\n"), sys.stdin.readline().rstrip("\n")
    if not token or (model_auth == "token" and not model_key):
        raise ValueError("Restart Setup with your participant credentials.")
    if model_auth == "maas" and not maas_subscription:
        raise ValueError("Set the workshop MaaS subscription before running Setup.")
    for url in (api, demo_url, pizza_url):
        https_url(url)
    if not pizza_url.endswith("/v1/chat/completions"):
        raise ValueError("Check the Pizza model chat URL in the workshop settings.")
    if guardrails_route or guardrails_model:
        guardrails_route = https_url(guardrails_route)
        if not guardrails_model or guardrails_route.endswith(("/v1", "/v1/chat/completions")):
            raise ValueError("Set the NeMo base route and chat model ID in the workshop settings.")
        safety_model = safety_model or SAFETY_MODEL

    workspace = Path(".workshop").resolve()
    workspace.mkdir(mode=0o700, exist_ok=True)
    kubeconfig = workspace / "workbench-kubeconfig"
    env_file = Path(".env")
    if env_file.is_symlink():
        raise ValueError("Use a local .env file in the workshop checkout.")
    cluster = {"server": api}
    if ca:
        cluster["certificate-authority-data"] = ca
    kube = {
        "apiVersion": "v1",
        "kind": "Config",
        "clusters": [{"name": "workshop", "cluster": cluster}],
        "users": [{"name": username, "user": {"token": token}}],
        "contexts": [{"name": "workshop", "context": {"cluster": "workshop", "user": username}}],
        "current-context": "workshop",
    }
    with TemporaryDirectory(prefix="setup-", dir=workspace) as pending:
        stage = Path(pending)
        staged_kubeconfig = stage / "kubeconfig"
        staged_kubeconfig.write_text(json.dumps(kube), encoding="utf-8")
        staged_kubeconfig.chmod(0o600)
        staged_env = stage / "env"
        environment = os.environ | {
            "KUBECONFIG": str(staged_kubeconfig),
            "WORKSHOP_NAMESPACE": pizza_namespace,
            "OPEN_SHELL_NAMESPACE": openshell_namespace,
            "SANDBOX_NAME": "pizza-order",
            "WORKSHOP_ENV_FILE": str(staged_env),
            "WORKSHOP_PYTHON": sys.executable,
        }
        current = subprocess.run(
            ["oc", "whoami", "--request-timeout=15s"], env=environment, capture_output=True,
            text=True, check=False, timeout=20,
        )
        if current.returncode or current.stdout.strip() != username:
            raise RuntimeError("The Workbench could not use your OpenShift session. Reopen Web Terminal and rerun Setup.")

        subprocess.run(["bash", "scripts/init_env.sh", "--configure-only"], env=environment, check=True)
        if maas_subscription:
            model_key = maas_key(pizza_url, maas_subscription, env=environment)
        probe_connections(demo_url, pizza_url, pizza_model, model_key, guardrails_route, guardrails_model, token)
        settings = dotenv_values(env_file, interpolate=False) | dotenv_values(staged_env, interpolate=False)
        settings.update({
            "KUBECONFIG": str(kubeconfig),
            "PIZZA_MODEL_SERVICE": "",
            "PIZZA_MAAS_SUBSCRIPTION": maas_subscription,
            "PIZZA_MODEL_URL": pizza_url,
            "PIZZA_MODEL": pizza_model,
            "PIZZA_MODEL_TOKEN": "" if maas_subscription else model_key,
        })
        if guardrails_route:
            print(f"Guardrails chat model: {guardrails_model}")
            print(f"Guardrails safety model: {safety_model}")
            settings.pop("GUARDRAILS_SAFETY_CONFIG", None)
            settings.update({
                "GUARDRAILS_ROUTE": guardrails_route,
                "GUARDRAILS_MODEL": guardrails_model,
                "GUARDRAILS_SAFETY_MODEL": safety_model,
            })
        staged_env.write_text(
            "# Generated by Web Terminal Setup\n" + "".join(
                f"{key}={json.dumps(value, ensure_ascii=False)}\n"
                for key, value in settings.items() if value is not None
            ),
            encoding="utf-8",
        )
        staged_env.chmod(0o600)
        staged_kubeconfig.replace(kubeconfig)
        staged_env.replace(env_file)


if __name__ == "__main__":
    try:
        configure(*sys.argv[1:])
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
