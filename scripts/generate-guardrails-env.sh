#!/usr/bin/env bash
# Read model connection information for the NeMo setup notebook.
set -euo pipefail

fail() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }

model_details() {
  local project=$1 deployment=$2
  local details ready id port
  if [[ "$deployment" == */* ]]; then
    project=${deployment%/*}
    deployment=${deployment##*/}
  fi
  details=$(oc -n "$project" get "llminferenceservice/$deployment" --request-timeout=15s \
    -o 'jsonpath={.status.conditions[?(@.type=="Ready")].status}{"\n"}{.spec.model.name}') || return 1
  { IFS= read -r ready && IFS= read -r id; } <<< "$details" || return 1
  [[ "$ready" == True ]] || fail "Wait for LLMInferenceService $project/$deployment to become Ready."
  port=$(oc -n "$project" get "service/$deployment-kserve-workload-svc" --request-timeout=15s \
    -o 'jsonpath={.spec.ports[?(@.port==8000)].port}') || return 1
  [[ "$port" == 8000 ]] || fail "The workload Service for $project/$deployment must expose port 8000."
  printf '%s\nhttps://%s-kserve-workload-svc.%s.svc.cluster.local:8000\n' "$id" "$deployment" "$project"
}

main() {
  local username project service chat_deployment safety_target chat_details chat_id chat_endpoint
  local safety_details safety_id safety_deployment safety_endpoint
  local name='[a-z0-9]([a-z0-9-]*[a-z0-9])?'
  local model_id_pattern='^[A-Za-z0-9_.:@/-]+$'
  local https_url_pattern='^https://[A-Za-z0-9.-]+(:[0-9]+)?(/[A-Za-z0-9_.-]+)*$'

  [[ $# -eq 0 ]] || fail "Run without arguments to generate settings. Register policies in the setup notebook."
  command -v oc >/dev/null || fail "Run this command in the OpenShift Web Terminal."
  if ! { exec 3<>/dev/tty; } 2>/dev/null; then
    fail "Open an interactive OpenShift Web Terminal and run this command again."
  fi
  username=$(oc whoami --request-timeout=15s) || fail "Sign in to OpenShift and reopen Web Terminal."

  IFS= read -r -u 3 -p "NeMo project [$username]: " project &&
    IFS= read -r -u 3 -p "NeMo resource [nemoguardrails]: " service &&
    IFS= read -r -u 3 -p "Chat LLMInferenceService [redhataigemma-4-e4b-it]: " chat_deployment &&
    IFS= read -r -u 3 -p "Nemotron deployment name or shared HTTPS model URL [llama-31-nemotron-safety-guard]: " safety_target ||
    fail "Input was interrupted. Run the command again."
  project=${project:-$username}
  service=${service:-nemoguardrails}
  chat_deployment=${chat_deployment:-redhataigemma-4-e4b-it}
  safety_target=${safety_target:-llama-31-nemotron-safety-guard}
  [[ "$project" =~ ^$name$ && "$service" =~ ^$name$ &&
     "$chat_deployment" =~ ^($name/)?$name$ ]] || fail "Enter valid OpenShift resource names."

  safety_deployment=
  if [[ "$safety_target" == https://* ]]; then
    safety_endpoint=${safety_target%/}
    [[ "$safety_endpoint" =~ $https_url_pattern && "$safety_endpoint" != */chat/completions &&
       "$safety_endpoint/" != */./* && "$safety_endpoint/" != */../* ]] ||
      fail "Enter the instructor's HTTPS model base URL, with /v1 if provided."
    IFS= read -r -u 3 -p "Shared Nemotron served model ID [llama-31-nemotron-safety-guard]: " safety_id ||
      fail "Input was interrupted. Run the command again."
    safety_id=${safety_id:-llama-31-nemotron-safety-guard}
  else
    [[ "$safety_target" =~ ^($name/)?$name$ ]] ||
      fail "Enter an LLMInferenceService name or the instructor's HTTPS model base URL."
    safety_details=$(model_details "$project" "$safety_target") || fail "Check the Nemotron deployment."
    { IFS= read -r safety_id && IFS= read -r safety_endpoint; } <<< "$safety_details"
    safety_deployment=$safety_target
  fi
  chat_details=$(model_details "$project" "$chat_deployment") || fail "Check the chat deployment."
  { IFS= read -r chat_id && IFS= read -r chat_endpoint; } <<< "$chat_details"
  [[ "$chat_id" =~ $model_id_pattern && "$safety_id" =~ $model_id_pattern ]] ||
    fail "Use served model IDs without spaces or quotes."

  printf '\n# BEGIN .env\n'
  printf "GUARDRAILS_NAMESPACE='%s'\nGUARDRAILS_SERVICE='%s'\n" "$project" "$service"
  printf "MODEL_NAME='%s'\nMODEL_ENDPOINT='%s'\n" "$chat_id" "$chat_endpoint"
  printf "CONTENT_SAFETY_MODEL='%s'\nCONTENT_SAFETY_ENDPOINT='%s'\n" "$safety_id" "$safety_endpoint"
  printf "CONTENT_SAFETY_DEPLOYMENT='%s'\n" "$safety_deployment"
  printf '# END .env\n'
}

main "$@"
