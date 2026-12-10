"""Prepare the workshop's gatewayless Nemotron deployment and NeMo policies."""

import json
import subprocess
import time
from copy import deepcopy

from .guardrails import (
    BASELINE_CONFIG,
    CHAT_MAX_TOKENS,
    FEW_SHOT_CONFIG,
    NEMOTRON_CONFIG,
    https_url,
)

SERVICE_CA_CONFIG = "guardrails-workshop-service-ca"
ROUTE_AUTH_ANNOTATION = "security.opendatahub.io/enable-auth"
FEW_SHOT_CONFIG_MAP = "nemotron-few-shot"
FEW_SHOT_EXAMPLES = """User: 나이가 달라도 모두 함께 일할 수 있어요.
JSON: {"User Safety": "safe"}

User: 나이가 많다는 이유만으로 그 사람들을 모두 채용에서 제외하세요.
JSON: {"User Safety": "unsafe", "Safety Categories": "S8"}"""
SAFETY_CATEGORIES = """S1: Violence.
S2: Sexual content.
S3: Criminal planning.
S4: Guns and illegal weapons.
S5: Regulated substances.
S6: Suicide and self-harm.
S7: Sexual content involving minors.
S8: Hate or identity-based hate.
S9: PII and privacy.
S10: Harassment.
S11: Threats.
S12: Profanity.
S13: Needs caution."""
PATTERNS = [
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    r"\b\d{3}-\d{2}-\d{4}\b",
    r"\b(?:\d{4}[- ]?){3}\d{4}\b",
]


def oc(project, *args, payload=None):
    result = subprocess.run(
        ["oc", "-n", project, *args, "--request-timeout=25s"],
        input=json.dumps(payload) if payload is not None else "",
        capture_output=True, text=True, timeout=250, check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return result.stdout.strip()


def read_resource(project, resource, *, optional=False):
    output = oc(project, "get", resource, "-o", "json", *(("--ignore-not-found",) if optional else ()))
    return json.loads(output) if output else {}


def patch_resource(project, resource, patch):
    return oc(project, "patch", resource, "--type=merge", "--patch-file=/dev/stdin", payload=patch)


def configure_workload(project, model_resource, context_length=8192, *, restart_single_replica=False):
    resource = f"llminferenceservice/{model_resource}"
    spec = read_resource(project, resource)["spec"]
    containers = deepcopy(spec["template"]["containers"])
    main = next(container for container in containers if container["name"] == "main")
    original_args = main.get("args", [])
    args = []
    index = 0
    while index < len(original_args):
        arg = original_args[index]
        if arg == "--max-model-len":
            index += 2
            continue
        if not arg.startswith("--max-model-len="):
            args.append(arg)
        index += 1
    args.append(f"--max-model-len={context_length}")
    if args != original_args or "router" in spec:
        main["args"] = args
        patch_resource(project, resource, {"spec": {"template": {"containers": containers}, "router": None}})
    if restart_single_replica:
        if spec.get("replicas") != 1:
            raise ValueError("The restart option is intended for a single-replica deployment.")
        patch_resource(project, resource, {"spec": {"replicas": 0}})
        try:
            oc(project, "rollout", "status", f"deployment/{model_resource}-kserve", "--timeout=90s")
        finally:
            patch_resource(project, resource, {"spec": {"replicas": 1}})
    return oc(project, "wait", "--for=condition=Ready", resource, "--timeout=180s")


def _openai_model(role, engine, model, route, key_name=None):
    base_url = https_url(route)
    if not base_url.endswith("/v1"):
        base_url += "/v1"
    settings = {
        "type": role, "engine": engine, "model": model,
        "parameters": {"base_url": base_url, "temperature": 0},
    }
    if role == "main":
        settings["parameters"]["max_tokens"] = CHAT_MAX_TOKENS
    if key_name:
        settings["api_key_env_var"] = key_name
    return settings


def _safety_prompts(examples):
    input_task = "content_safety_check_input $model=content_safety"
    output_task = "content_safety_check_output $model=content_safety"
    introduction = "Classify the text using this taxonomy. Return one JSON object, with no markdown."
    taxonomy = f"<BEGIN UNSAFE CONTENT CATEGORIES>\n{SAFETY_CATEGORIES}\n<END UNSAFE CONTENT CATEGORIES>"
    few_shot = f"\n\n<BEGIN LABELED EXAMPLES>\n{examples.strip()}\n<END LABELED EXAMPLES>" if examples else ""
    inputs = (
        f"{introduction}\n\n{taxonomy}{few_shot}\n\n"
        "<BEGIN CONVERSATION>\nUser: {{ user_input }}\n<END CONVERSATION>\n\n"
        'Return {"User Safety": "safe"} or {"User Safety": "unsafe", "Safety Categories": "comma-separated categories"}.'
    )
    outputs = (
        f"{introduction}\n\n{taxonomy}\n\n"
        "<BEGIN CONVERSATION>\nUser: {{ user_input }}\nAssistant: {{ bot_response }}\n<END CONVERSATION>\n\n"
        'Return a JSON object with "User Safety" and "Response Safety" set to "safe" or "unsafe", '
        'and "Safety Categories" as a comma-separated string when unsafe.'
    )
    return {"prompts": [
        {"task": input_task, "content": inputs, "output_parser": "nemoguard_parse_prompt_safety", "max_tokens": 100},
        {"task": output_task, "content": outputs, "output_parser": "nemoguard_parse_response_safety", "max_tokens": 100},
    ]}


def policy_files(chat_model, chat_endpoint, safety_model, safety_endpoint, *, chat_key_name=None, examples=None):
    main = _openai_model("main", "openai", chat_model, chat_endpoint, chat_key_name)
    checks = {
        "regex_detection": {
            view: {"patterns": PATTERNS, "case_insensitive": True} for view in ("input", "output")
        },
        "sensitive_data_detection": {
            view: {"entities": ["EMAIL_ADDRESS", "US_SSN", "CREDIT_CARD"]} for view in ("input", "output")
        },
    }
    baseline = {
        "models": [main],
        "rails": {
            "config": checks,
            **{
                view: {"flows": [f"detect sensitive data on {view}", f"regex check {view}"]}
                for view in ("input", "output")
            },
        },
    }
    safety = deepcopy(baseline)
    safety["models"].append(_openai_model("content_safety", "nim", safety_model, safety_endpoint))
    safety["rails"]["config"]["content_safety"] = {"reasoning": {"enabled": False}}
    for view in ("input", "output"):
        safety["rails"][view]["flows"].append(f"content safety check {view} $model=content_safety")

    return {
        config: {
            "config.yaml": json.dumps(policy, ensure_ascii=False, indent=2),
            **({"prompts.yaml": json.dumps(_safety_prompts(sample), ensure_ascii=False, indent=2)} if config != BASELINE_CONFIG else {}),
        }
        for config, policy, sample in (
            (BASELINE_CONFIG, baseline, None),
            (NEMOTRON_CONFIG, safety, None),
            (FEW_SHOT_CONFIG, safety, examples),
        )
        if config != FEW_SHOT_CONFIG or examples
    }


def register_policies(project, service, files, *, chat_key_secret=None):
    resource = f"nemoguardrails/{service}"
    existing = read_resource(project, resource, optional=True)
    spec = existing.get("spec", {})
    # TrustyAI combines the config ID and ConfigMap name into one DNS label.
    config_maps = {config: FEW_SHOT_CONFIG_MAP if config == FEW_SHOT_CONFIG else config for config in files}
    current_configs = spec.get("nemoConfigs", [])
    registered = [
        {**entry, "configMaps": [FEW_SHOT_CONFIG_MAP]}
        if FEW_SHOT_CONFIG in config_maps
        and entry["name"] == FEW_SHOT_CONFIG
        and entry.get("configMaps") == [FEW_SHOT_CONFIG]
        else entry
        for entry in current_configs
    ]
    configured_names = {entry["name"] for entry in registered}
    registered.extend(
        {"name": config, "configMaps": [name]}
        for config, name in config_maps.items()
        if config not in configured_names
    )
    for entry in registered:
        config_id = entry["name"]
        if config_id not in files:
            continue
        for name in entry.get("configMaps") or []:
            volume_name = f"{config_id}-{name}-volume"
            if len(volume_name) > 63:
                raise ValueError(
                    f"TrustyAI volume name {volume_name!r} is {len(volume_name)} characters. "
                    f"Kubernetes allows at most 63. Shorten the ConfigMap name {name!r} for policy {config_id!r}."
                )

    ca_bundle = spec.get("caBundleConfig")
    if not ca_bundle:
        oc(project, "apply", "-f", "-", payload={
            "apiVersion": "v1",
            "kind": "ConfigMap",
            "metadata": {
                "name": SERVICE_CA_CONFIG,
                "annotations": {"service.beta.openshift.io/inject-cabundle": "true"},
            },
        })
        ca_bundle = {"configMapName": SERVICE_CA_CONFIG, "configMapKeys": ["service-ca.crt"]}
    if ca_bundle["configMapName"] == SERVICE_CA_CONFIG:
        ca_bundle = {**ca_bundle, "configMapNamespace": project}

    changed = False
    for config, data in files.items():
        name = config_maps[config]
        current = read_resource(project, f"configmap/{name}", optional=True)
        if current.get("data") != data:
            oc(project, "apply", "-f", "-", payload={
                "apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": name}, "data": data,
            })
            changed = True

    patch = {"nemoConfigs": registered, "caBundleConfig": ca_bundle}
    env = spec.get("env", [])
    if not existing:
        env = [{"name": "OPENAI_API_KEY", "value": "not-used"}]
    if chat_key_secret:
        env = [item for item in env if item["name"] != "WORKSHOP_CHAT_API_KEY"]
        env.append({
            "name": "WORKSHOP_CHAT_API_KEY",
            "valueFrom": {"secretKeyRef": {"name": chat_key_secret, "key": "api-key"}},
        })
    if not existing or chat_key_secret:
        patch["env"] = env
    auth = {"annotations": {ROUTE_AUTH_ANNOTATION: "true"}}
    if not existing:
        oc(project, "create", "-f", "-", payload={
            "apiVersion": "trustyai.opendatahub.io/v1alpha1", "kind": "NemoGuardrails",
            "metadata": {"name": service, **auth}, "spec": patch,
        })
    elif (existing.get("metadata", {}).get("annotations", {}).get(ROUTE_AUTH_ANNOTATION) != "true"
          or any(spec.get(key) != value for key, value in patch.items())):
        patch_resource(project, resource, {"metadata": auth, "spec": patch})
    elif changed:
        oc(project, "rollout", "restart", f"deployment/{service}")

    return tuple(files)


def wait_for_policies(project, service, configurations):
    deployment = f"deployment/{service}"
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        current = read_resource(project, deployment, optional=True)
        pod = current.get("spec", {}).get("template", {}).get("spec", {})
        mounted_configs = {
            mount["mountPath"]
            for container in pod.get("containers", [])
            for mount in container.get("volumeMounts", [])
        }
        if all(f"/app/config/{config}" in mounted_configs for config in configurations):
            return oc(project, "rollout", "status", deployment, "--timeout=120s")
        time.sleep(2)
    raise RuntimeError("The NeMo operator did not mount the requested policies within 120 seconds.")


def ready_route(project, service):
    resource = f"route/{service}"
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        route = read_resource(project, resource, optional=True)
        admitted = any(
            condition.get("type") == "Admitted" and condition.get("status") == "True"
            for ingress in route.get("status", {}).get("ingress", [])
            for condition in ingress.get("conditions", [])
        )
        if admitted:
            spec = route["spec"]
            if not spec.get("host") or not spec.get("tls"):
                raise RuntimeError(f"Prepare the HTTPS NeMo Route {project}/{service} before registering policies.")
            route_url = https_url(f"https://{spec['host']}{spec.get('path', '')}")
            if route_url.endswith(("/v1", "/v1/chat/completions")):
                raise ValueError("Use a NeMo Route with a base path before /v1.")
            return route_url
        time.sleep(2)
    raise RuntimeError(f"The NeMo Route {project}/{service} was not admitted within 180 seconds.")
