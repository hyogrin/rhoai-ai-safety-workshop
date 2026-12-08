#!/usr/bin/env bash
# Invoked in the assigned Workbench by setup-workshop.sh.
set +x
set -euo pipefail
umask 077

[[ $# == 11 || $# == 12 ]] || { echo "Start Setup from the OpenShift Web Terminal." >&2; exit 1; }
unset access_token model_key
IFS= read -r access_token
IFS= read -r model_key
[[ -n "$access_token" ]] || { echo "No participant session was supplied." >&2; exit 1; }

bin="$PWD/.workshop/bin"
mkdir -p "$bin"
export PATH="$bin:$PATH"
if ! command -v uv >/dev/null; then
  curl -fsSL https://astral.sh/uv/0.11.16/install.sh |
    UV_INSTALL_DIR="$bin" UV_NO_MODIFY_PATH=1 sh
fi
if ! command -v oc >/dev/null; then
  case "$(uname -m)" in
    x86_64) mirror_arch=x86_64; cli_arch=amd64 ;;
    aarch64|arm64) mirror_arch=arm64; cli_arch=arm64 ;;
    *) echo "The Workbench architecture is unsupported." >&2; exit 1 ;;
  esac
  oc_release=4.21.15
  archive=openshift-client-linux-$cli_arch-rhel8-$oc_release.tar.gz
  source_url=https://mirror.openshift.com/pub/openshift-v4/$mirror_arch/clients/ocp/$oc_release
  downloads=$(mktemp -d)
  trap 'rm -rf -- "$downloads"' EXIT
  curl -fsSL --retry 2 "$source_url/$archive" -o "$downloads/$archive"
  curl -fsSL --retry 2 "$source_url/sha256sum.txt" -o "$downloads/sha256sum.txt"
  (
    cd "$downloads"
    awk -v archive="$archive" '$2 == archive' sha256sum.txt | sha256sum --check
    tar -xzf "$archive" oc
  )
  mv "$downloads/oc" "$bin/oc"
fi

uv sync --locked --group evaluation
# Put the Workbench-local tools on PATH for notebooks launched by Jupyter.
.venv/bin/python -m ipykernel install --user \
  --name compulsory-pizza --display-name 'Python 3.12 (compulsory pizza)' \
  --env PATH "$PATH"
printf '%s\n' "$access_token" "$model_key" |
  .venv/bin/python scripts/setup-workbench.py "$@"
