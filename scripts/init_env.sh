#!/usr/bin/env bash
# Install the upstream Agent Sandbox controller, official OpenShell chart, and workshop APIs.
set -euo pipefail
mode=all
if [[ ${1:-} == --configure-only || ${1:-} == --install-only || ${1:-} == --prepare-workbench ]]; then
  mode=${1#--}
  shift
fi
if [[ $# -ne 0 ]]; then
  echo "Usage: bash scripts/init_env.sh [--configure-only | --install-only | --prepare-workbench]" >&2
  exit 1
fi
if [[ -n ${BASH_SOURCE[0]:-} ]]; then
  cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
fi
if [[ ! -f pyproject.toml || ! -f charts/compulsory-pizza/Chart.yaml ]]; then
  echo "Run the workshop installer from a checkout of the repository." >&2
  exit 1
fi
environment_file=${WORKSHOP_ENV_FILE:-.env}
if [[ "$mode" != install-only && ( -e "$environment_file" || -L "$environment_file" ) ]]; then
  echo "Warning: .env already exists in this checkout. Installation skipped to preserve its settings." >&2
  exit 0
fi

openshell_version=0.1.9
agent_sandbox_version=1.0.12
workshop_namespace=${WORKSHOP_NAMESPACE:-compulsory-pizza}
openshell_namespace=${OPEN_SHELL_NAMESPACE:-compulsory-pizza-openshell}
controller_namespace=${AGENT_SANDBOX_NAMESPACE:-agent-sandbox-system}
sandbox_name=${SANDBOX_NAME:-pizza-order}

dependencies=()
if [[ "$mode" != prepare-workbench ]]; then
  dependencies+=(oc)
fi
if [[ "$mode" != install-only ]]; then
  dependencies+=(uv curl tar)
fi
if [[ "$mode" == all || "$mode" == install-only ]]; then
  dependencies+=(helm)
fi
for dependency in "${dependencies[@]}"; do
  command -v "$dependency" >/dev/null || { echo "Required command: $dependency" >&2; exit 1; }
done

for name in "$workshop_namespace" "$openshell_namespace" "$controller_namespace" "$sandbox_name"; do
  if [[ ! "$name" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?$ || ${#name} -gt 63 ]]; then
    echo "Expected a DNS label of at most 63 characters: $name" >&2
    exit 1
  fi
done

if [[ "$mode" == prepare-workbench ]]; then
  cluster_api=${WORKSHOP_CLUSTER_API:?Run Setup from the OpenShift Web Terminal.}
else
  identity=$(oc whoami --request-timeout=15s)
  cluster_api=$(oc whoami --show-server)
  echo "Configuring compulsory pizza on $cluster_api as $identity."
fi

if [[ "$mode" != install-only ]]; then
  case "$(uname -s)/$(uname -m)" in
    Darwin/arm64) platform=aarch64-apple-darwin ;;
    Linux/aarch64|Linux/arm64) platform=aarch64-unknown-linux-musl ;;
    Linux/x86_64) platform=x86_64-unknown-linux-musl ;;
    *) echo "Run this script on an OpenShift AI Linux workbench or a supported macOS/Linux host." >&2; exit 1 ;;
  esac

  python=${WORKSHOP_PYTHON:-}
  if [[ -z "$python" ]]; then
    python=$(uv run --locked --no-dev python -c 'import sys; print(sys.executable)')
  fi
  tool_dir="$PWD/.workshop/bin/$openshell_version/$platform"
  if [[ ! -x "$tool_dir/openshell" ]]; then
    mkdir -p "$tool_dir"
    asset="openshell-$platform.tar.gz"
    download_url="https://github.com/NVIDIA/OpenShell/releases/download/v$openshell_version"
    curl -fsSL --retry 2 -o "$tool_dir/$asset" "$download_url/$asset"
    curl -fsSL --retry 2 -o "$tool_dir/checksums.txt" "$download_url/openshell-checksums-sha256.txt"
    "$python" - "$tool_dir" "$asset" <<'PY'
import hashlib
from pathlib import Path
import sys

directory, asset = Path(sys.argv[1]), sys.argv[2]
checksums = dict(
    (filename.lstrip("*"), checksum)
    for checksum, filename in (
        line.split(maxsplit=1) for line in (directory / "checksums.txt").read_text().splitlines()
        if line.strip()
    )
)
if hashlib.sha256((directory / asset).read_bytes()).hexdigest() != checksums.get(asset):
    sys.exit(f"Checksum verification failed for {asset}")
PY
    tar -xzf "$tool_dir/$asset" -C "$tool_dir" openshell
  fi
fi

if [[ "$mode" == all || "$mode" == install-only ]]; then
  crd=$(oc get crd sandboxes.agents.x-k8s.io --ignore-not-found -o name)
  controller=$(oc -n "$controller_namespace" get deployment agent-sandbox-controller --ignore-not-found -o name)
  if [[ -z "$crd" && -z "$controller" && "$controller_namespace" == agent-sandbox-system ]]; then
    echo "Installing upstream Agent Sandbox v$agent_sandbox_version."
    oc apply -f "https://github.com/kubernetes-sigs/agent-sandbox/releases/download/v$agent_sandbox_version/sandbox.yaml"
  elif [[ -z "$crd" || -z "$controller" ]]; then
    echo "Agent Sandbox CRD and controller do not match. Check AGENT_SANDBOX_NAMESPACE and the existing installation." >&2
    exit 1
  else
    echo "Reusing the existing Agent Sandbox controller."
  fi
  oc wait --for=condition=Established crd/sandboxes.agents.x-k8s.io --timeout=120s
  oc -n "$controller_namespace" rollout status deployment/agent-sandbox-controller --timeout=180s

  helm upgrade --install openshell \
    oci://ghcr.io/nvidia/openshell/helm-chart \
    --version "$openshell_version" --namespace "$openshell_namespace" --create-namespace \
    --set 'fullnameOverride=openshell,podSecurityContext.fsGroup=null,securityContext.runAsUser=null' \
    --set 'supervisor.podSecurityContext.runAsUser=null,supervisor.podSecurityContext.runAsGroup=null,supervisor.podSecurityContext.fsGroup=null' \
    --wait --timeout 10m
  helm upgrade --install compulsory-pizza charts/compulsory-pizza \
    --namespace "$workshop_namespace" --create-namespace --wait --timeout 5m
elif [[ "$mode" == configure-only ]]; then
  oc -n "$openshell_namespace" get service openshell --request-timeout=15s >/dev/null
  oc -n "$openshell_namespace" get secret openshell-client-tls --request-timeout=15s -o name >/dev/null
  oc -n "$workshop_namespace" get service compulsory-pizza-menu compulsory-pizza-checkout compulsory-pizza-travel \
    --request-timeout=15s >/dev/null
fi

if [[ "$mode" == install-only ]]; then
  echo "Infrastructure ready for $workshop_namespace and $openshell_namespace."
  exit 0
fi

"$python" - "$environment_file" "$workshop_namespace" "$openshell_namespace" "$sandbox_name" "$tool_dir/openshell" "$cluster_api" <<'PY'
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

keys = ("WORKSHOP_NAMESPACE", "OPEN_SHELL_NAMESPACE", "SANDBOX_NAME", "OPEN_SHELL_CLI", "WORKSHOP_CLUSTER_API")
settings = dict(zip(keys, sys.argv[2:], strict=True))
env_file = Path(sys.argv[1])
with NamedTemporaryFile(mode="w", prefix=".env.workshop.", dir=env_file.parent, encoding="utf-8") as pending:
    pending.write("# Generated by scripts/init_env.sh\n")
    for key, value in settings.items():
        pending.write(f"{key}={json.dumps(value, ensure_ascii=False)}\n")
    pending.flush()
    # Publish the complete file only if no other process has created .env.
    try:
        env_file.hardlink_to(pending.name)
    except FileExistsError:
        sys.exit("Warning: .env was created during installation. Its settings have been preserved.")
PY

if [[ "$mode" != prepare-workbench ]]; then
  echo "Infrastructure ready. Open notebooks/00_pizza_order.ipynb."
fi
if [[ "$mode" == all ]]; then
  echo "For the browser demo, run make -C demo dev and then make -C demo start from the repository root."
fi
