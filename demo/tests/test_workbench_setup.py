import json
from io import StringIO
from pathlib import Path
from runpy import run_path
from stat import S_IMODE
from subprocess import CompletedProcess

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


@pytest.mark.parametrize("reachable", [True, False])
@pytest.mark.parametrize("safety_args, safety_model", [
    ((), "llama-31-nemotron-safety-guard"),
    (("nemotron-workshop-id",), "nemotron-workshop-id"),
])
def test_setup_applies_settings_only_after_connection_checks(
    tmp_path, monkeypatch, reachable, safety_args, safety_model,
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", StringIO("participant-session\nparticipant-model-key\n"))
    env_file = Path(".env")
    env_file.write_text("CUSTOM_SETTING=keep\nPIZZA_MODEL_SERVICE=previous-service\n")
    kubeconfig = Path(".workshop/workbench-kubeconfig")
    kubeconfig.parent.mkdir()
    kubeconfig.write_text("existing login")
    configure = run_path(str(SETUP))["configure"]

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
            ARGS[9], ARGS[10], "participant-session",
        )
        if not reachable:
            raise RuntimeError("Route unavailable")

    monkeypatch.setattr("subprocess.run", command)
    monkeypatch.setitem(configure.__globals__, "probe_connections", probe)
    if not reachable:
        with pytest.raises(RuntimeError, match="Route unavailable"):
            configure(*ARGS, *safety_args)
        assert env_file.read_text() == "CUSTOM_SETTING=keep\nPIZZA_MODEL_SERVICE=previous-service\n"
        assert kubeconfig.read_text() == "existing login"
        return

    configure(*ARGS, *safety_args)
    env = dotenv_values(env_file)
    assert env["CUSTOM_SETTING"] == "keep"
    assert env["PIZZA_MODEL_SERVICE"] == ""
    assert env["PIZZA_MODEL_TOKEN"] == "participant-model-key"
    assert env["GUARDRAILS_SAFETY_MODEL"] == safety_model
    assert env["KUBECONFIG"] == str(kubeconfig.resolve())
    assert "participant-session" not in env_file.read_text()
    assert S_IMODE(env_file.stat().st_mode) == S_IMODE(kubeconfig.stat().st_mode) == 0o600
