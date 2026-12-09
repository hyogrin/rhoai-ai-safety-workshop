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
repository=https://github.com/hyogrin/rhoai-ai-safety-workshop.git

deploy_demo() (
  if [[ -n ${BASH_SOURCE[0]:-} && -f "$(dirname -- "${BASH_SOURCE[0]}")/deploy-workshop-demo.sh" ]]; then
    bash "$(dirname -- "${BASH_SOURCE[0]}")/deploy-workshop-demo.sh" "$username"
    exit
  fi
  command -v git >/dev/null || fail "Git is required in the OpenShift Web Terminal."
  checkout=$(mktemp -d)
  trap 'rm -rf -- "$checkout"' EXIT
  git clone --quiet --depth 1 --branch "$revision" "$repository" "$checkout" </dev/null
  bash "$checkout/scripts/deploy-workshop-demo.sh" "$username"
)

demo_ready() {
  local shell_project
  shell_project=$(sed -n '3p' <<< "$config")
  [[ -n "$shell_project" ]] || return 1
  oc -n "$project" get deployment/demo-app deployment/backend route/demo-app -o json --request-timeout=15s |
    jq -e '[.items[] | select(.kind == "Deployment")] as $deployments |
      ($deployments | length == 2) and
      all($deployments[]; (.spec.replicas // 1) > 0 and
        .status.observedGeneration == .metadata.generation and
        .status.updatedReplicas == .spec.replicas and .status.availableReplicas == .spec.replicas) and
      any(.items[]; .kind == "Route" and
        any(.status.ingress[]?.conditions[]?; .type == "Admitted" and .status == "True"))' >/dev/null &&
    oc -n "$shell_project" get statefulset/openshell -o json --request-timeout=15s |
      jq -e '(.spec.replicas // 1) > 0 and .status.observedGeneration == .metadata.generation and
        .status.readyReplicas == .spec.replicas' >/dev/null
}

read_settings() {
  oc -n "$1" get configmap "ai-safety-setup-$username" --request-timeout=15s \
    -o 'jsonpath={.data.username}{"\n"}{.data.workshopNamespace}{"\n"}{.data.openshellNamespace}{"\n"}{.data.demoURL}{"\n"}{.data.pizzaModelURL}{"\n"}{.data.pizzaModel}{"\n"}{.data.pizzaModelAuth}{"\n"}{.data.guardrailsRoute}{"\n"}{.data.guardrailsModel}{"\n"}{.data.guardrailsSafetyModel}{"\n"}{.data.pizzaMaaSSubscription}'
}

workbenches=$(oc -n "$project" get notebooks.kubeflow.org --request-timeout=15s \
  -o 'jsonpath={range .items[*]}{.metadata.name}{"\n"}{end}')
workbench=${WORKBENCH_NAME:-$workbenches}
if [[ -z "${WORKBENCH_NAME:-}" && $'\n'"$workbenches"$'\n' == *$'\nmy-workbench\n'* ]]; then
  workbench=my-workbench
fi
[[ "$workbench" =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] ||
  fail "Expected one assigned Workbench. If your project has several, set WORKBENCH_NAME to the one shown in Showroom."
container=$(oc -n "$project" get notebooks.kubeflow.org "$workbench" --request-timeout=15s \
  -o 'jsonpath={.spec.template.spec.containers[0].name}')
[[ -n "$container" ]] || fail "The assigned Workbench has no notebook container."
oc -n "$project" rollout status "statefulset/$workbench" --timeout=120s ||
  fail "Start the assigned Workbench in OpenShift AI and rerun Setup."

if [[ -n "${WORKSHOP_SETUP_NAMESPACE:-}" ]]; then
  config=$(read_settings "$WORKSHOP_SETUP_NAMESPACE") || fail "Workshop settings for $username are missing or inaccessible."
else
  command -v jq >/dev/null || fail "jq is required in the OpenShift Web Terminal."
  config=$(read_settings "$project" 2>/dev/null) || config=
  if [[ -n "$config" ]] && demo_ready 2>/dev/null; then
    echo "Reusing the demo in $project."
  elif [[ -z "$config" ]] && config=$(read_settings ai-safety-demo 2>/dev/null) && [[ -n "$config" ]]; then
    echo "Using the demo assigned to $username."
  else
    echo "Deploying the demo in $project."
    deploy_demo
    config=$(read_settings "$project")
    demo_ready || fail "The demo Deployments and Route in $project must be ready before Setup can continue."
  fi
fi

fields=()
while IFS= read -r value; do
  fields+=("$value")
done <<< "$config"
for index in {0..8}; do
  [[ -n "${fields[$index]:-}" ]] || fail "The workshop settings are incomplete. Check with your instructor."
done
[[ "${fields[0]}" == "$username" ]] ||
  fail "The workshop settings do not match your account."

# Earlier demo releases recorded MaaS as token authentication in the Setup ConfigMap.
subscription=${fields[10]:-}
if [[ "${fields[6]}" == token && "${fields[4]}" == https://maas.* ]]; then
  domain=$(oc get ingress.config.openshift.io cluster -o 'jsonpath={.spec.domain}' --request-timeout=15s 2>/dev/null) || domain=
  if [[ -n "$domain" && "${fields[4]}" == "https://maas.$domain/"* ]]; then
    subscription=$(oc -n "${fields[1]}" get deployment/backend --request-timeout=15s \
      -o 'jsonpath={.spec.template.spec.containers[?(@.name=="backend")].env[?(@.name=="PIZZA_MAAS_SUBSCRIPTION")].value}' 2>/dev/null) || subscription=
    if [[ -n "$subscription" ]]; then
      fields[6]=maas
    fi
  fi
fi
setup_fields=("${fields[@]:0:9}")
if [[ "${fields[6]}" == maas ]]; then
  [[ -n "$subscription" ]] || fail "The workshop MaaS subscription is missing."
  setup_fields+=("${fields[9]:-}" "$subscription")
elif [[ -n "${fields[9]:-}" ]]; then
  setup_fields+=("${fields[9]}")
fi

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
  maas|none) ;;
  *) fail "Unknown model authentication setting. Check with your instructor." ;;
esac

runner=$(cat <<'WORKBENCH'
  set -euo pipefail
  repository=$1
  revision=$2
  shift 2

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
  if [[ "$branch" == "$revision" ]]; then
    git -c pull.rebase=false pull --quiet --ff-only origin "$revision" </dev/null || {
      echo "The Workbench checkout could not fast-forward to $revision. Save your changes before updating it." >&2
      exit 1
    }
  elif [[ "$(git rev-parse HEAD)" != "$(git rev-parse --verify "refs/tags/$revision^{commit}" 2>/dev/null)" ]]; then
    echo "The Workbench checkout must be on release $revision." >&2
    exit 1
  fi

  if [[ ! -f scripts/setup-workbench.sh ]]; then
    echo "The selected workshop release is missing scripts/setup-workbench.sh." >&2
    exit 1
  fi
  exec bash scripts/setup-workbench.sh "$@"
WORKBENCH
)

echo "Preparing $project/$workbench for $username."
printf '%s\n' "$token" "$model_key" |
  oc -n "$project" exec -i "statefulset/$workbench" -c "$container" -- \
    bash -c "$runner" bash "$repository" "$revision" "$api" "$ca" "${setup_fields[@]}"
echo "Setup complete. Open the Demo App and Workbench tabs in Showroom."
printf 'Demo App: %s\n' "${fields[3]}"
