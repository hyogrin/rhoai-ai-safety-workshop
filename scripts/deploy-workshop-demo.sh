#!/usr/bin/env bash
# Run as a workshop operator from the release checkout.
set +x
set -euo pipefail

fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# -eq 2 ]] || fail "Usage: bash scripts/deploy-workshop-demo.sh <participant> <values-file>"
participant=$1
values=$(cd -- "$(dirname -- "$2")" && pwd)/$(basename -- "$2")
[[ -f "$values" ]] || fail "Workshop values file not found."
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

for tool in oc helm jq openssl; do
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
helm_options=(
  --namespace "$participant" -f "$values"
  --set-string "routeHost=$host,clusterAPI=$api,oauthIssuer=$issuer,oauthClientID=$client,oauthSecretName=workshop-oauth"
  --set-json "participants=$participants"
)
helm template "$release" "$chart" "${helm_options[@]}" >/dev/null

WORKSHOP_NAMESPACE="$participant" OPEN_SHELL_NAMESPACE="$openshell_project" bash scripts/init_env.sh --install-only

umask 077
secret_file=$(mktemp)
trap 'rm -- "$secret_file"' EXIT
oc -n "$participant" get secret workshop-oauth --ignore-not-found -o json |
  jq -jr '.data["client-secret"] // empty | @base64d' > "$secret_file"
if [[ ! -s "$secret_file" ]]; then
  openssl rand -hex 32 | tr -d '\n' > "$secret_file"
fi
oc -n "$participant" create secret generic workshop-oauth --from-file="client-secret=$secret_file" --dry-run=client -o json |
  oc apply --server-side --field-manager=ai-safety-workshop -f -
jq -n --arg name "$client" --arg callback "$callback" --rawfile secret "$secret_file" '{
    apiVersion:"oauth.openshift.io/v1", kind:"OAuthClient", metadata:{name:$name},
    secret:$secret, redirectURIs:[$callback], grantMethod:"auto"}' |
  oc apply --server-side --field-manager=ai-safety-workshop -f -

helm upgrade --install "$release" "$chart" "${helm_options[@]}" --wait --timeout 5m
printf 'Demo App: https://%s\n' "$host"
