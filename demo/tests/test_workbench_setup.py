import json
from io import BytesIO, StringIO
from pathlib import Path
from runpy import run_path
from stat import S_IMODE
from subprocess import CompletedProcess
from urllib.error import HTTPError

import pytest
from dotenv import dotenv_values

from pizza_workshop import guardrails

SETUP = Path(__file__).resolve().parents[2] / "scripts" / "setup-workbench.py"
ARGS = (
    "https://api.example.invalid:6443",
    "user1",
    "pizza-shell-user1",
    "https://pizza.example.invalid",
    "https://model.example.invalid/v1/chat/completions",
    "pizza-model",
    "token",
    "https://guardrails.example.invalid",
    "guardrails-model",
)


@pytest.mark.parametrize("model_auth, model_key", [("token", "pizza-key"), ("none", ""), ("maas", "")])
def test_probe_leaves_room_for_model_reasoning(monkeypatch, model_auth, model_key):
    probe = run_path(str(SETUP))["probe_connections"]
    requests = []

    class ModelEndpoint:
        def open(self, request, *, timeout):
            if isinstance(request, str):
                raise HTTPError(request, 401, "Unauthorized", None, None)
            payload = json.loads(request.data)
            requests.append(request.full_url)
            assert request.get_header("Authorization") == (f"Bearer {model_key}" if model_key else None)
            assert payload["temperature"] == 0
            # The workshop model used 21 completion tokens for this short reply.
            content = "hello." if payload["max_tokens"] >= 21 else None
            return BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

    monkeypatch.setitem(probe.__globals__, "build_opener", lambda *_: ModelEndpoint())
    probe(*ARGS[3:6], model_key, model_auth)
    assert requests == ([] if model_auth == "maas" else [ARGS[4]])


@pytest.mark.parametrize("reachable", [True, False])
@pytest.mark.parametrize("model_auth", ["token", "maas"])
@pytest.mark.parametrize("guardrails_enabled, safety_args, safety_model", [
    (True, (), "llama-31-nemotron-safety-guard"),
    (True, ("nemotron-workshop-id",), "nemotron-workshop-id"),
    (False, (), "previous-safety-model"),
])
def test_setup_applies_settings_only_after_connection_checks(
    tmp_path, monkeypatch, reachable, model_auth, guardrails_enabled, safety_args, safety_model,
):
    monkeypatch.chdir(tmp_path)
    model_key = "" if model_auth == "maas" else "participant-model-key"
    monkeypatch.setattr("sys.stdin", StringIO(f"{model_key}\n"))
    env_file = Path(".env")
    existing_env = (
        "CUSTOM_SETTING=keep\nPIZZA_MODEL_SERVICE=previous-service\n"
        "GUARDRAILS_ROUTE=https://previous-guardrails.example.invalid\n"
        "GUARDRAILS_MODEL=previous-chat-model\nGUARDRAILS_SAFETY_MODEL=previous-safety-model\n"
        "KUBECONFIG=.workshop/workbench-kubeconfig\n"
    )
    env_file.write_text(existing_env)
    kubeconfig = Path(".workshop/workbench-kubeconfig")
    kubeconfig.parent.mkdir()
    kubeconfig.write_text("existing login")
    configure = run_path(str(SETUP))["configure"]
    route, model = ARGS[7:] if guardrails_enabled else ("", "")
    args = (*ARGS[:6], model_auth, route, model)
    subscription = "workshop-subscription" if model_auth == "maas" else ""
    optional_args = (safety_args[0] if safety_args else "", subscription) if subscription else safety_args

    monkeypatch.setenv("KUBECONFIG", str(tmp_path / "active-cli-config"))

    def command(args, *, env, **options):
        assert env["KUBECONFIG"] == str(tmp_path / "active-cli-config")
        assert env["WORKSHOP_CLUSTER_API"] == ARGS[0]
        assert env["WORKSHOP_NAMESPACE"] == "user1"
        assert env["OPEN_SHELL_NAMESPACE"] == "pizza-shell-user1"
        assert args == ["bash", "scripts/init_env.sh", "--prepare-workbench"]
        Path(env["WORKSHOP_ENV_FILE"]).write_text("WORKSHOP_NAMESPACE=user1\n")
        return CompletedProcess(args, 0)

    def probe(*args):
        assert kubeconfig.read_text() == "existing login"
        assert args == (*ARGS[3:6], model_key, model_auth)
        if not reachable:
            raise RuntimeError("Route unavailable")

    monkeypatch.setattr("subprocess.run", command)
    monkeypatch.setitem(configure.__globals__, "probe_connections", probe)
    if not reachable:
        with pytest.raises(RuntimeError, match="Route unavailable"):
            configure(*args, *optional_args)
        assert env_file.read_text() == existing_env
        assert kubeconfig.read_text() == "existing login"
        return

    configure(*args, *optional_args)
    env = dotenv_values(env_file)
    assert env["CUSTOM_SETTING"] == "keep"
    assert env["PIZZA_MODEL_SERVICE"] == ""
    assert env["PIZZA_MODEL_TOKEN"] == model_key
    assert env["PIZZA_MAAS_SUBSCRIPTION"] == subscription
    assert env["GUARDRAILS_ROUTE"] == (route or "https://previous-guardrails.example.invalid")
    assert env["GUARDRAILS_MODEL"] == (model or "previous-chat-model")
    assert env["GUARDRAILS_SAFETY_MODEL"] == safety_model
    assert "KUBECONFIG" not in env
    assert kubeconfig.read_text() == "existing login"
    assert list(kubeconfig.parent.iterdir()) == [kubeconfig]
    assert S_IMODE(env_file.stat().st_mode) == 0o600


@pytest.mark.parametrize("username", ["user1", "system:serviceaccount:user1:my-workbench", None])
def test_guardrails_checks_the_active_user_before_reading_a_token(tmp_path, monkeypatch, username):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GUARDRAILS_ROUTE=https://guardrails.example.invalid\nGUARDRAILS_MODEL=chat\n"
        "KUBECONFIG=.workshop/workbench-kubeconfig\n"
    )
    commands = []

    def oc(*command, timeout):
        commands.append(command)
        assert timeout == 15
        if username is None:
            raise RuntimeError("Unauthorized")
        return "user-token" if "-t" in command else username

    monkeypatch.setattr(guardrails, "run", oc)
    if username == "user1":
        assert guardrails.load_connection(env_file).token == "user-token"
        assert commands == [("oc", "whoami", "--request-timeout=10s"), ("oc", "whoami", "-t", "--request-timeout=10s")]
    else:
        with pytest.raises(ValueError, match="Sign in to OpenShift from the Workbench Terminal"):
            guardrails.load_connection(env_file)
        assert commands == [("oc", "whoami", "--request-timeout=10s")]
