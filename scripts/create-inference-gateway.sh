#!/usr/bin/env bash
# Create the default OpenShift AI inference Gateway (openshift-ai-inference).
#
# An LLMInferenceService deployed without "Publish as MaaS" leaves spec.router.gateway empty,
# so KServe attaches its HTTPRoute to openshift-ingress/openshift-ai-inference. Without that
# Gateway the model reports Ready=False (RefsInvalid) even when its workload is healthy, and
# the deployment wizard warns "No Gateways found".
#
# Run once per cluster as a cluster administrator. Safe to rerun.
#
# Optional environment variables:
#   ALLOWED_ROUTES  All (default) lets every namespace attach routes. Selector limits attachment
#                   to namespaces labeled inference-gateway-access=true and labels the namespaces
#                   that already contain an LLMInferenceService.
#   TLS_SECRET      TLS Secret in openshift-ingress for the HTTPS listener. Defaults to the
#                   default IngressController certificate, then router-certs-default.
#   RECONCILE       true (default) asks LLMInferenceServices stuck on the missing Gateway to
#                   reconcile by updating an annotation. Set to false to skip.
#   WAIT_TIMEOUT    How long to wait for the Gateway to be programmed. Default 300s.
#
# Reference: Red Hat OpenShift AI 3.5, "Deploy models using Distributed Inference with llm-d",
# Configure the inference gateway on OpenShift Container Platform.
set -euo pipefail

GATEWAY_NAME=openshift-ai-inference
GATEWAY_NAMESPACE=openshift-ingress
CONTROLLER=openshift.io/gateway-controller/v1
ALLOWED_ROUTES=${ALLOWED_ROUTES:-All}
RECONCILE=${RECONCILE:-true}
WAIT_TIMEOUT=${WAIT_TIMEOUT:-300s}
ACCESS_LABEL=inference-gateway-access

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
info() { printf '%s\n' "$*"; }

command -v oc >/dev/null || fail "oc is required."
oc whoami --request-timeout=15s >/dev/null 2>&1 || fail "Log in to the cluster with oc first."
[[ "$ALLOWED_ROUTES" == All || "$ALLOWED_ROUTES" == Selector ]] ||
  fail "ALLOWED_ROUTES must be All or Selector."

oc api-resources --api-group=gateway.networking.k8s.io -o name 2>/dev/null | grep -q '^gateways' ||
  fail "The Gateway API is not available. Install OpenShift 4.19+ with Gateway API enabled."
oc auth can-i create gatewayclasses.gateway.networking.k8s.io >/dev/null 2>&1 &&
  oc auth can-i create gateways.gateway.networking.k8s.io -n "$GATEWAY_NAMESPACE" >/dev/null 2>&1 ||
  fail "Run as a cluster administrator. Creating GatewayClasses and Gateways in $GATEWAY_NAMESPACE requires it."

info "Cluster: $(oc whoami --show-server)  User: $(oc whoami)"

# GatewayClass. controllerName is immutable, so refuse to reuse a class owned by another controller.
existing_controller=$(oc get gatewayclass "$GATEWAY_NAME" --ignore-not-found -o jsonpath='{.spec.controllerName}')
if [[ -n "$existing_controller" && "$existing_controller" != "$CONTROLLER" ]]; then
  fail "GatewayClass $GATEWAY_NAME already uses controller $existing_controller. Remove it or review it manually."
fi
oc apply -f - <<EOF
apiVersion: gateway.networking.k8s.io/v1
kind: GatewayClass
metadata:
  name: $GATEWAY_NAME
spec:
  controllerName: $CONTROLLER
EOF

# TLS certificate for the HTTPS listener.
if [[ -z "${TLS_SECRET:-}" ]]; then
  TLS_SECRET=$(oc get ingresscontroller default -n openshift-ingress-operator \
    -o jsonpath='{.spec.defaultCertificate.name}' 2>/dev/null || true)
  TLS_SECRET=${TLS_SECRET:-router-certs-default}
fi
oc get secret "$TLS_SECRET" -n "$GATEWAY_NAMESPACE" >/dev/null 2>&1 ||
  fail "TLS Secret $GATEWAY_NAMESPACE/$TLS_SECRET was not found. Set TLS_SECRET to an existing kubernetes.io/tls Secret."
info "Using TLS Secret: $GATEWAY_NAMESPACE/$TLS_SECRET"

if [[ "$ALLOWED_ROUTES" == Selector ]]; then
  allowed_routes=$(cat <<EOF
        namespaces:
          from: Selector
          selector:
            matchLabels:
              $ACCESS_LABEL: "true"
EOF
)
else
  allowed_routes=$(cat <<EOF
        namespaces:
          from: All
EOF
)
fi

oc apply -f - <<EOF
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata:
  name: $GATEWAY_NAME
  namespace: $GATEWAY_NAMESPACE
  labels:
    istio.io/rev: openshift-gateway
spec:
  gatewayClassName: $GATEWAY_NAME
  listeners:
    - name: https
      port: 443
      protocol: HTTPS
      allowedRoutes:
$allowed_routes
      tls:
        mode: Terminate
        certificateRefs:
          - group: ""
            kind: Secret
            name: $TLS_SECRET
EOF

if [[ "$ALLOWED_ROUTES" == Selector ]]; then
  info "Labeling namespaces that contain an LLMInferenceService with $ACCESS_LABEL=true."
  oc label namespace "$GATEWAY_NAMESPACE" "$ACCESS_LABEL=true" --overwrite >/dev/null
  while IFS= read -r ns; do
    [[ -n "$ns" ]] && oc label namespace "$ns" "$ACCESS_LABEL=true" --overwrite >/dev/null && info "  labeled $ns"
  done < <(oc get llminferenceservice -A -o jsonpath='{range .items[*]}{.metadata.namespace}{"\n"}{end}' 2>/dev/null | sort -u)
  info "Label new model projects with: oc label namespace <project> $ACCESS_LABEL=true"
fi

info "Waiting up to $WAIT_TIMEOUT for Gateway $GATEWAY_NAMESPACE/$GATEWAY_NAME to be programmed..."
oc wait gateway/"$GATEWAY_NAME" -n "$GATEWAY_NAMESPACE" --for=condition=Programmed --timeout="$WAIT_TIMEOUT" ||
  fail "The Gateway is not programmed. Check: oc describe gateway $GATEWAY_NAME -n $GATEWAY_NAMESPACE"

if [[ "$RECONCILE" == true ]]; then
  stuck=$(oc get llminferenceservice -A -o jsonpath='{range .items[*]}{.metadata.namespace}{" "}{.metadata.name}{" "}{.status.conditions[?(@.type=="Ready")].reason}{"\n"}{end}' 2>/dev/null |
    awk '$3 == "RefsInvalid" {print $1 "/" $2}')
  for item in $stuck; do
    oc annotate llminferenceservice "${item#*/}" -n "${item%%/*}" \
      "workshop.redhat.com/gateway-reconcile=$(date +%s)" --overwrite >/dev/null && info "Requested reconcile: $item"
  done
fi

oc get gateway "$GATEWAY_NAME" -n "$GATEWAY_NAMESPACE" -o wide
info "Done. LLMInferenceServices without a MaaS Gateway can now attach to $GATEWAY_NAMESPACE/$GATEWAY_NAME."
