#!/usr/bin/env bash
# Run from the OpenShift Web Terminal as a workshop participant.
set +x
set -euo pipefail

fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# -le 1 ]] || fail "Usage: bash setup-workshop.sh [release-branch-or-tag]"
revision=${1:-main}
[[ "$revision" =~ ^[a-zA-Z0-9][a-zA-Z0-9./_-]*$ ]] || fail "Use a valid workshop branch or tag."
command -v oc >/dev/null || fail "Open the Web Terminal in the OpenShift console."

username=$(oc whoami --request-timeout=15s)
[[ "$username" =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$ ]] ||
  fail "Open the Web Terminal with your assigned workshop account."
project=$username
read_settings() {
  oc -n "$1" get configmap "ai-safety-setup-$username" --request-timeout=15s \
    -o 'jsonpath={.data.username}{"\n"}{.data.workshopNamespace}{"\n"}{.data.openshellNamespace}{"\n"}{.data.demoURL}{"\n"}{.data.pizzaModelURL}{"\n"}{.data.pizzaModel}{"\n"}{.data.pizzaModelAuth}{"\n"}{.data.guardrailsRoute}{"\n"}{.data.guardrailsModel}{"\n"}{.data.guardrailsSafetyModel}'
}
config=$(
  if [[ -n "${WORKSHOP_SETUP_NAMESPACE:-}" ]]; then
    read_settings "$WORKSHOP_SETUP_NAMESPACE"
  else
    read_settings "$project" 2>/dev/null || read_settings ai-safety-demo
  fi
) ||
  fail "Workshop settings for $username are missing or inaccessible. Check with your instructor."
fields=()
while IFS= read -r value; do
  fields+=("$value")
done <<< "$config"
for index in {0..8}; do
  [[ -n "${fields[$index]:-}" ]] || fail "The workshop settings are incomplete. Check with your instructor."
done
[[ "${fields[0]}" == "$username" ]] ||
  fail "The workshop settings do not match your account."
setup_fields=("${fields[@]:0:9}")
if [[ -n "${fields[9]:-}" ]]; then
  setup_fields+=("${fields[9]}")
fi

workbenches=$(oc -n "$project" get notebooks.kubeflow.org --request-timeout=15s \
  -o 'jsonpath={range .items[*]}{.metadata.name}{"\n"}{end}')
workbench=${WORKBENCH_NAME:-$workbenches}
[[ "$workbench" =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] ||
  fail "Expected one assigned Workbench. If your project has several, set WORKBENCH_NAME to the one shown in Showroom."
container=$(oc -n "$project" get notebooks.kubeflow.org "$workbench" --request-timeout=15s \
  -o 'jsonpath={.spec.template.spec.containers[0].name}')
[[ -n "$container" ]] || fail "The assigned Workbench has no notebook container."
oc -n "$project" rollout status "statefulset/$workbench" --timeout=120s ||
  fail "Start the assigned Workbench in OpenShift AI and rerun Setup."

api=$(oc whoami --show-server)
ca=$(oc config view --raw --minify --flatten -o 'jsonpath={.clusters[0].cluster.certificate-authority-data}')
unset token model_key
token=$(oc whoami -t --request-timeout=15s)
[[ -n "$token" ]] || fail "Reopen the Web Terminal with your workshop account to refresh your session."

model_key=
case "${fields[6]}" in
  token)
    IFS= read -rs -p "Paste your pizza model API key: " model_key </dev/tty
    printf '\n' >&2
    [[ -n "$model_key" ]] || fail "A participant model API key is required."
    ;;
  none) ;;
  *) fail "Unknown model authentication setting. Check with your instructor." ;;
esac

runner=$(cat <<'WORKBENCH'
  set -euo pipefail
  repository=https://github.com/hyogrin/rhoai-ai-safety-workshop.git
  revision=$1
  shift
  cd /opt/app-root/src
  if [[ ! -e rhoai-ai-safety-workshop ]]; then
    git clone --depth 1 --branch "$revision" "$repository" rhoai-ai-safety-workshop </dev/null
  fi
  cd rhoai-ai-safety-workshop
  origin=$(git config --get remote.origin.url || true)
  if [[ "$origin" != "$repository" && "$origin" != "${repository%.git}" ]]; then
    echo "The existing rhoai-ai-safety-workshop directory belongs to a different checkout." >&2
    exit 1
  fi
  branch=$(git branch --show-current)
  if [[ "$branch" != "$revision" ]] &&
    [[ "$(git rev-parse HEAD)" != "$(git rev-parse --verify "refs/tags/$revision^{commit}" 2>/dev/null)" ]]; then
    echo "The Workbench checkout must be on release $revision." >&2
    exit 1
  fi
  if [[ ! -f scripts/setup-workbench.sh ]]; then
    echo "Update your existing checkout to the workshop release and rerun Setup." >&2
    exit 1
  fi
  exec bash scripts/setup-workbench.sh "$@"
WORKBENCH
)

echo "Preparing $project/$workbench for $username."
printf '%s\n' "$token" "$model_key" |
  oc -n "$project" exec -i "statefulset/$workbench" -c "$container" -- \
    bash -c "$runner" bash "$revision" "$api" "$ca" "${setup_fields[@]}"
echo "Setup complete. Open the Demo App and Workbench tabs in Showroom."
printf 'Demo App: %s\n' "${fields[3]}"
