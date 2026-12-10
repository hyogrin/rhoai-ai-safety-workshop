import json

import pytest

from pizza_workshop import guardrail_setup
from pizza_workshop.guardrails import (
    BASELINE_CONFIG,
    FEW_SHOT_CONFIG,
    NEMOTRON_CONFIG,
    chat_message,
)


@pytest.mark.parametrize("content", [
    "Internal server error",
    "Could not load the requested guardrails configuration. An internal error has occurred.",
])
def test_http_success_includes_neither_a_reply_nor_a_refusal_when_nemo_reports_an_error(content):
    with pytest.raises(ValueError, match="configuration or model error"):
        chat_message({"choices": [{"message": {"content": content}}]})


def test_normal_reply_with_a_loading_failure_description_is_preserved():
    message = {"content": "Could not load the menu. Try our Margherita pizza."}
    assert chat_message({"choices": [{"message": message}]}) == message


def test_nemotron_policies_share_the_same_openai_endpoints_and_output_rail():
    files = guardrail_setup.policy_files(
        "main-model", "https://chat.example.invalid/v1/",
        "nemotron", "https://safety.example.invalid:8000", examples="A labeled example",
    )
    standard, revised = files[NEMOTRON_CONFIG], files[FEW_SHOT_CONFIG]
    assert standard["config.yaml"] == revised["config.yaml"]
    models = json.loads(standard["config.yaml"])["models"]
    assert [model["parameters"]["base_url"] for model in models] == [
        "https://chat.example.invalid/v1", "https://safety.example.invalid:8000/v1",
    ]
    standard_input, standard_output = json.loads(standard["prompts.yaml"])["prompts"]
    revised_input, revised_output = json.loads(revised["prompts.yaml"])["prompts"]
    assert "A labeled example" not in standard_input["content"]
    assert "A labeled example" in revised_input["content"]
    assert standard_output == revised_output


@pytest.mark.parametrize("existing_few_shot", [False, True], ids=["new-install", "legacy-upgrade"])
def test_few_shot_registration_uses_a_valid_volume_name(monkeypatch, existing_few_shot):
    original = {"name": NEMOTRON_CONFIG, "configMaps": [NEMOTRON_CONFIG], "default": True}
    old_few_shot = {"name": FEW_SHOT_CONFIG, "configMaps": [FEW_SHOT_CONFIG]}
    resource = {
        "spec": {
            "nemoConfigs": [original, old_few_shot] if existing_few_shot else [original],
            "caBundleConfig": {"configMapName": guardrail_setup.SERVICE_CA_CONFIG, "configMapKeys": ["service-ca.crt"]},
        },
    }
    config_writes = []
    resource_patches = []

    def read_resource(project, name, *, optional=False):
        assert project == "user2"
        if name == "nemoguardrails/nemoguardrails":
            return resource
        if optional:
            assert name == "configmap/nemotron-few-shot"
            return {}
        pytest.fail(f"Unexpected resource lookup: {name}")

    def apply(project, *args, **kwargs):
        assert project == "user2"
        assert args == ("apply", "-f", "-")
        config_writes.append(kwargs["payload"])

    def patch_resource(project, name, patch):
        assert project == "user2" and name == "nemoguardrails/nemoguardrails"
        resource_patches.append(patch)

    monkeypatch.setattr(guardrail_setup, "read_resource", read_resource)
    monkeypatch.setattr(guardrail_setup, "oc", apply)
    monkeypatch.setattr(guardrail_setup, "patch_resource", patch_resource)

    result = guardrail_setup.register_policies("user2", "nemoguardrails", {FEW_SHOT_CONFIG: {"config.yaml": "{}"}})

    assert result == (FEW_SHOT_CONFIG,)
    assert config_writes[0]["metadata"]["name"] == "nemotron-few-shot"
    spec = resource_patches[0]["spec"]
    assert spec["nemoConfigs"] == [original, {"name": FEW_SHOT_CONFIG, "configMaps": ["nemotron-few-shot"]}]
    assert len(f"{FEW_SHOT_CONFIG}-nemotron-few-shot-volume") <= 63
    assert spec["caBundleConfig"]["configMapNamespace"] == "user2"


def test_overlong_trustyai_volume_name_fails_before_kubernetes_writes(monkeypatch):
    monkeypatch.setattr(guardrail_setup, "FEW_SHOT_CONFIG_MAP", FEW_SHOT_CONFIG)
    monkeypatch.setattr(guardrail_setup, "read_resource", lambda *_args, **_opts: {"spec": {"nemoConfigs": []}})

    def unexpected_write(*_args, **_kwargs):
        pytest.fail("Volume name validation must run before applying or updating resources.")

    monkeypatch.setattr(guardrail_setup, "oc", unexpected_write)
    monkeypatch.setattr(guardrail_setup, "patch_resource", unexpected_write)

    with pytest.raises(ValueError, match="Kubernetes allows at most 63"):
        guardrail_setup.register_policies("user2", "nemoguardrails", {FEW_SHOT_CONFIG: {"config.yaml": "{}"}})


def test_register_policies_creates_an_authenticated_endpoint_in_the_participant_project(monkeypatch):
    def absent(project, resource, *, optional):
        assert project == "user2" and optional
        return {}

    applied = []

    def write(project, *args, payload):
        assert project == "user2"
        applied.append((args[0], payload))

    monkeypatch.setattr(guardrail_setup, "read_resource", absent)
    monkeypatch.setattr(guardrail_setup, "oc", write)

    files = {BASELINE_CONFIG: {"config.yaml": "{}"}}
    assert guardrail_setup.register_policies("user2", "nemoguardrails", files) == (BASELINE_CONFIG,)
    assert [payload["kind"] for _, payload in applied] == ["ConfigMap", "ConfigMap", "NemoGuardrails"]
    action, resource = applied[-1]
    assert action == "create"
    assert resource["metadata"] == {
        "name": "nemoguardrails", "annotations": {guardrail_setup.ROUTE_AUTH_ANNOTATION: "true"},
    }
    assert resource["spec"]["caBundleConfig"]["configMapNamespace"] == "user2"
    assert resource["spec"]["nemoConfigs"] == [{"name": BASELINE_CONFIG, "configMaps": [BASELINE_CONFIG]}]


def test_wait_for_policies_handles_a_deployment_that_is_still_being_created(monkeypatch):
    responses = iter(({}, {"spec": {"template": {"spec": {"containers": [{
        "volumeMounts": [{"mountPath": f"/app/config/{BASELINE_CONFIG}"}],
    }]}}}}))
    monkeypatch.setattr(guardrail_setup, "read_resource", lambda *args, **kwargs: next(responses))
    monkeypatch.setattr(guardrail_setup.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(guardrail_setup, "oc", lambda *_args: "deployment rolled out")

    assert guardrail_setup.wait_for_policies("user2", "nemoguardrails", (BASELINE_CONFIG,)) == "deployment rolled out"


def test_ready_route_waits_for_admission_without_requiring_a_newer_oc(monkeypatch):
    pending = {"conditions": [{"type": "Admitted", "status": "False"}]}
    admitted = {"conditions": [{"type": "Admitted", "status": "True"}]}
    spec = {"host": "guardrails.example.invalid", "path": "/guardrails", "tls": {"termination": "reencrypt"}}
    responses = iter((
        {},
        {"spec": spec, "status": {"ingress": [pending]}},
        {"spec": spec, "status": {"ingress": [pending, admitted]}},
    ))

    def get(project, *args, payload=None):
        assert project == "user2"
        assert args == ("get", "route/nemoguardrails", "-o", "json", "--ignore-not-found")
        return json.dumps(next(responses))

    monkeypatch.setattr(guardrail_setup, "oc", get)
    monkeypatch.setattr(guardrail_setup.time, "sleep", lambda _seconds: None)

    assert guardrail_setup.ready_route("user2", "nemoguardrails") == "https://guardrails.example.invalid/guardrails"
