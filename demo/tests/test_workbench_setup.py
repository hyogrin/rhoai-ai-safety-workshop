import json
from io import BytesIO, StringIO
from pathlib import Path
from runpy import run_path
from stat import S_IMODE
from subprocess import CompletedProcess
from urllib.error import HTTPError

import pytest
from dotenv import dotenv_values

SETUP = Path(__file__).resolve().parents[2] / "scripts" / "setup-workbench.py"
ARGS = (
    "https://api.example.invalid:6443",
    "test-ca",
    "user1",
    "user1",
    "pizza-shell-user1",
    "https://pizza.example.invalid",
    "https://model.example.invalid/v1/chat/completions",
    "pizza-model",
    "token",
    "https://guardrails.example.invalid",
    "guardrails-model",
)


@pytest.mark.parametrize("guardrails_enabled", [True, False])
def test_probe_leaves_room_for_model_reasoning(monkeypatch, guardrails_enabled):
    probe = run_path(str(SETUP))["probe_connections"]
    requests = []

    class ModelEndpoint:
        def open(self, request, *, timeout):
            if isinstance(request, str):
                raise HTTPError(request, 401, "Unauthorized", None, None)
            payload = json.loads(request.data)
            requests.append((request.full_url, payload.get("guardrails", {}).get("config_id")))
            assert payload["temperature"] == 0
            # The workshop model used 21 completion tokens for this short reply.
            content = "hello." if payload["max_tokens"] >= 21 else None
            return BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

    monkeypatch.setitem(probe.__globals__, "build_opener", lambda *_: ModelEndpoint())
    route, model = ARGS[9:] if guardrails_enabled else ("", "")
    probe(ARGS[5], ARGS[6], ARGS[7], "pizza-key", route, model, "session")
    assert requests[0] == (ARGS[6], None)
    assert len(requests) == (4 if guardrails_enabled else 1)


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
    monkeypatch.setattr("sys.stdin", StringIO(f"participant-session\n{model_key}\n"))
    env_file = Path(".env")
    existing_env = (
        "CUSTOM_SETTING=keep\nPIZZA_MODEL_SERVICE=previous-service\n"
        "GUARDRAILS_ROUTE=https://previous-guardrails.example.invalid\n"
        "GUARDRAILS_MODEL=previous-chat-model\nGUARDRAILS_SAFETY_MODEL=previous-safety-model\n"
    )
    env_file.write_text(existing_env)
    kubeconfig = Path(".workshop/workbench-kubeconfig")
    kubeconfig.parent.mkdir()
    kubeconfig.write_text("existing login")
    configure = run_path(str(SETUP))["configure"]
    route, model = ARGS[9:] if guardrails_enabled else ("", "")
    args = (*ARGS[:8], model_auth, route, model)
    subscription = "workshop-subscription" if model_auth == "maas" else ""
    optional_args = (safety_args[0] if safety_args else "", subscription) if subscription else safety_args

    def command(args, *, env, **options):
        requested_kubeconfig = json.loads(Path(env["KUBECONFIG"]).read_text())
        assert requested_kubeconfig["clusters"][0]["cluster"]["certificate-authority-data"] == "test-ca"
        assert requested_kubeconfig["users"][0]["user"]["token"] == "participant-session"
        assert "participant-session" not in args
        assert env["WORKSHOP_NAMESPACE"] == "user1"
        assert env["OPEN_SHELL_NAMESPACE"] == "pizza-shell-user1"
        if args[0] == "oc":
            assert args[1] == "whoami"
            return CompletedProcess(args, 0, stdout="user1\n")
        assert args == ["bash", "scripts/init_env.sh", "--configure-only"]
        Path(env["WORKSHOP_ENV_FILE"]).write_text("WORKSHOP_NAMESPACE=user1\n")
        return CompletedProcess(args, 0)

    def probe(*args):
        assert kubeconfig.read_text() == "existing login"
        assert args == (
            ARGS[5], ARGS[6], ARGS[7], "participant-model-key",
            route, model, "participant-session",
        )
        if not reachable:
            raise RuntimeError("Route unavailable")

    def issue_key(url, name, *, env):
        assert name == subscription
        assert url == ARGS[6]
        assert Path(env["KUBECONFIG"]).parent != kubeconfig.parent
        assert json.loads(Path(env["KUBECONFIG"]).read_text())["users"][0]["user"]["token"] == "participant-session"
        return "participant-model-key"

    monkeypatch.setattr("subprocess.run", command)
    monkeypatch.setitem(configure.__globals__, "probe_connections", probe)
    monkeypatch.setitem(configure.__globals__, "maas_key", issue_key)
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
    assert env["KUBECONFIG"] == str(kubeconfig.resolve())
    assert "participant-session" not in env_file.read_text()
    assert S_IMODE(env_file.stat().st_mode) == S_IMODE(kubeconfig.stat().st_mode) == 0o600
