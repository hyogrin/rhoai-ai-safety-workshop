#!/usr/bin/env bash
# Deploy the demo for one participant from the release checkout.
set +x
set -euo pipefail

fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# -ge 1 && $# -le 2 ]] || fail "Usage: bash scripts/deploy-workshop-demo.sh <participant> [values-file]"
participant=$1
values=
if [[ $# -eq 2 ]]; then
  values=$(cd -- "$(dirname -- "$2")" && pwd)/$(basename -- "$2")
  [[ -f "$values" ]] || fail "Workshop values file not found."
fi
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

for tool in oc helm jq od; do
  command -v "$tool" >/dev/null || fail "Required command: $tool"
done

openshell_project=${OPEN_SHELL_NAMESPACE:-pizza-shell-$participant}
for project in "$participant" "$openshell_project"; do
  [[ "$project" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?$ && ${#project} -le 63 ]] ||
    fail "Expected a valid OpenShift namespace: $project"
done
[[ "$participant" != "$openshell_project" ]] || fail "Use a separate OpenShell namespace."
(( ${#participant} <= 54 )) || fail "The participant name is too long for its demo Route."
oc get namespace "$participant" -o name >/dev/null

api=$(oc whoami --show-server)
issuer=$(oc get --raw '/.well-known/oauth-authorization-server' | jq -er '.issuer')
domain=$(oc get ingress.config.openshift.io cluster -o jsonpath='{.spec.domain}')
[[ -n "$domain" ]] || fail "The cluster ingress domain is unavailable."
host="demo-app-$participant.$domain"
client="ai-safety-workshop-$participant"
callback="https://$host/api/v1/workshop/auth/callback"
participants=$(jq -cn --arg user "$participant" --arg shell "$openshell_project" '{($user): [$user, $shell]}')

release=ai-safety-demo
chart=charts/workshop-demo

umask 077
temporary=$(mktemp -d)
trap 'rm -rf -- "$temporary"' EXIT
if [[ -z "$values" ]]; then
  release_values="$temporary/release-values.json"
  if ! helm -n "$participant" get values "$release" -o json 2>/dev/null | jq -e 'objects' > "$release_values"; then
    printf '{}\n' > "$release_values"
  fi
  if jq -e '.setup | objects | length > 0' "$release_values" >/dev/null; then
    values="$release_values"
  else
    values="$temporary/values.json"
    model_service=${PIZZA_MODEL_SERVICE:-$(jq -r '.modelService // empty' "$release_values")}
    model_service=${model_service:-$participant/redhataigemma-4-e4b-it}
    model_project=${model_service%/*}
    model_name=${model_service##*/}
    [[ "$model_service" == */* && -n "$model_project" && -n "$model_name" ]] ||
      fail "Set PIZZA_MODEL_SERVICE to <project>/<LLMInferenceService>."
    model=$(oc -n "$model_project" get llminferenceservice "$model_name" -o json --request-timeout=15s) ||
      fail "Prepare the workshop chat model $model_service before running Setup."
    model_url=$(jq -er 'select(any(.status.conditions[]?; .type == "Ready" and .status == "True")) | .status.url | strings' <<< "$model") ||
      fail "The workshop chat model $model_service must be Ready."
    model_id=$(jq -er '.spec.model.name | strings | select(length > 0)' <<< "$model")
    [[ "$model_url" == "https://maas.$domain/"* ]] || fail "Publish $model_service through this cluster's MaaS gateway."

    guardrails_route=${GUARDRAILS_ROUTE:-}
    if [[ -z "$guardrails_route" ]]; then
      guardrails_host=$(oc -n "${GUARDRAILS_NAMESPACE:-$participant}" get route nemoguardrails --request-timeout=15s \
        -o 'jsonpath={.spec.host}') || fail "Prepare the workshop NeMo Route or set GUARDRAILS_ROUTE."
      [[ -n "$guardrails_host" ]] || fail "The workshop NeMo Route has no hostname."
      guardrails_route="https://$guardrails_host"
    fi
    subscription=${PIZZA_MAAS_SUBSCRIPTION:-$(jq -r '.modelMaaSSubscription // empty' "$release_values")}
    jq --arg service "$model_service" --arg subscription "${subscription:-workshop-gemma4-premium}" \
      --arg chatURL "${model_url%/}/v1/chat/completions" --arg chatModel "$model_id" \
      --arg guardrailsRoute "$guardrails_route" --arg guardrailsModel "${GUARDRAILS_MODEL:-$model_id}" \
      --arg safetyModel "${GUARDRAILS_SAFETY_MODEL:-llama-31-nemotron-safety-guard}" '. + {
        modelService: $service, modelMaaSSubscription: $subscription, caConfigMap: (.caConfigMap // "kube-root-ca.crt"),
        setup: {pizzaModelURL: $chatURL, pizzaModel: $chatModel, pizzaModelAuth: "maas",
                guardrailsRoute: $guardrailsRoute, guardrailsModel: $guardrailsModel, guardrailsSafetyModel: $safetyModel}
      }' "$release_values" > "$values"
  fi
fi

helm_options=(
  --namespace "$participant" -f "$values"
  --set-string "routeHost=$host,clusterAPI=$api,oauthIssuer=$issuer,oauthClientID=$client,oauthSecretName=workshop-oauth"
  --set-json "participants=$participants"
)
helm template "$release" "$chart" "${helm_options[@]}" >/dev/null

WORKSHOP_NAMESPACE="$participant" OPEN_SHELL_NAMESPACE="$openshell_project" bash scripts/init_env.sh --install-only

secret_file="$temporary/client-secret"
oc -n "$participant" get secret workshop-oauth --ignore-not-found -o json |
  jq -jr '.data["client-secret"] // empty | @base64d' > "$secret_file"
if [[ ! -s "$secret_file" ]]; then
  od -An -N32 -tx1 /dev/urandom | tr -d '[:space:]' > "$secret_file"
fi
oc -n "$participant" create secret generic workshop-oauth --from-file="client-secret=$secret_file" --dry-run=client -o json |
  oc apply --server-side --field-manager=ai-safety-workshop -f -
jq -n --arg name "$client" --arg callback "$callback" --rawfile secret "$secret_file" '{
    apiVersion:"oauth.openshift.io/v1", kind:"OAuthClient", metadata:{name:$name},
    secret:$secret, redirectURIs:[$callback], grantMethod:"auto"}' |
  oc apply --server-side --field-manager=ai-safety-workshop -f -

helm upgrade --install "$release" "$chart" "${helm_options[@]}" --wait --timeout 5m
oc -n "$participant" wait route/demo-app --timeout=90s \
  --for='jsonpath={.status.ingress[0].conditions[?(@.type=="Admitted")].status}=True'
printf 'Demo App: https://%s\n' "$host"
