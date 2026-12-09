#!/usr/bin/env bash
# Prepare the notebook environment and, during participant Setup, its connections.
set +x
set -euo pipefail
umask 077

prepare_only=false
if [[ $# -eq 3 && "$1" == --prepare-environment ]]; then
  prepare_only=true
  workbench_root=$2
  release_source=$3
else
  [[ $# -ge 11 && $# -le 13 ]] || { echo "Start Setup from the OpenShift Web Terminal." >&2; exit 1; }
  unset access_token model_key
  IFS= read -r access_token
  IFS= read -r model_key
  [[ -n "$access_token" ]] || { echo "No participant session was supplied." >&2; exit 1; }
  workbench_root=$(dirname -- "$PWD")
fi

runtime="$workbench_root/.ai-safety-workbench"
bin="$runtime/bin"
mkdir -p "$bin"
export PATH="$bin:$PATH"
# The Workbench image can supply a different default index and virtual environment.
export UV_DEFAULT_INDEX=https://pypi.org/simple
export UV_PROJECT_ENVIRONMENT="$runtime/.venv"
python="$UV_PROJECT_ENVIRONMENT/bin/python"
temporary=$(mktemp -d)
trap 'rm -rf -- "$temporary"' EXIT
if ! command -v uv >/dev/null; then
  curl -fsSL https://astral.sh/uv/0.11.16/install.sh |
    UV_INSTALL_DIR="$bin" UV_NO_MODIFY_PATH=1 sh
fi
if [[ "$prepare_only" == false ]] && ! command -v oc >/dev/null; then
  case "$(uname -m)" in
    x86_64) mirror_arch=x86_64; cli_arch=amd64 ;;
    aarch64|arm64) mirror_arch=arm64; cli_arch=arm64 ;;
    *) echo "The Workbench architecture is unsupported." >&2; exit 1 ;;
  esac
  oc_release=4.21.15
  archive=openshift-client-linux-$cli_arch-rhel8-$oc_release.tar.gz
  source_url=https://mirror.openshift.com/pub/openshift-v4/$mirror_arch/clients/ocp/$oc_release
  downloads="$temporary/oc"
  mkdir -p "$downloads"
  curl -fsSL --retry 2 "$source_url/$archive" -o "$downloads/$archive"
  curl -fsSL --retry 2 "$source_url/sha256sum.txt" -o "$downloads/sha256sum.txt"
  (
    cd "$downloads"
    awk -v archive="$archive" '$2 == archive' sha256sum.txt | sha256sum --check
    tar -xzf "$archive" oc
  )
  mv "$downloads/oc" "$bin/oc"
fi

sync_options=(--locked --group evaluation)
if [[ "$prepare_only" == true ]]; then
  for manifest in pyproject.toml uv.lock; do
    curl -fsSL --retry 2 "$release_source/$manifest" -o "$temporary/$manifest"
  done
  # Keep the editable workshop package if a participant has already run Setup.
  sync_options+=(--project "$temporary" --no-install-project --inexact)
fi
if ! uv sync --check --offline "${sync_options[@]}" >/dev/null 2>&1; then
  uv sync "${sync_options[@]}"
fi

# Reuse the user kernel when it already points to this environment and its tools.
if ! "$python" - <<'PY'
import os
import sys
from jupyter_client.kernelspec import KernelSpecManager, NoSuchKernel

try:
    kernel = KernelSpecManager().get_kernel_spec("compulsory-pizza")
except NoSuchKernel:
    raise SystemExit(1) from None

matches = kernel.argv[0] == sys.executable and kernel.env.get("PATH") == os.environ["PATH"]
raise SystemExit(0 if matches else 1)
PY
then
  "$python" -m ipykernel install --user \
    --name compulsory-pizza --display-name 'Python 3.12 (compulsory pizza)' \
    --env PATH "$PATH"
fi

if [[ "$prepare_only" == true ]]; then
  echo "AI Safety notebook environment ready."
  exit 0
fi

printf '%s\n' "$access_token" "$model_key" |
  "$python" scripts/setup-workbench.py "$@"
