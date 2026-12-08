# Deploy the AI Safety on Red Hat AI Showroom

This guide is for workshop operators. The Showroom's [Setup page](../content/modules/ROOT/pages/setup.adoc) gives participants one command to run in the OpenShift Web Terminal.

## 1. Identify the participant services

Use one pizza service namespace and one OpenShell namespace per participant. Keep the namespaces dedicated to the workshop. Each OpenShell gateway has its own client TLS Secret and sandbox resources.

The operator installer deploys the three mock pizza APIs and the demo in the participant's project. It installs the participant's OpenShell gateway in a separate project and reuses the cluster's Agent Sandbox controller.

Reserve the participant project and an OpenShell project such as `user2` and `pizza-shell-user2`. The installer creates the OpenShell project when needed.

For Part 2, prepare the TrustyAI-managed NeMo service and two model endpoints. Use the main chat LLM for generation and Nemotron Safety Guard 8B for input and output classification. Follow the [model and environment settings in Module 2](../content/modules/ROOT/pages/guardrail-02.adoc) and the instructor's `05_guardrail_setup.ipynb` notebook. Smoke-test `guardrail-regex-only` and both Nemotron configurations with a participant identity and verify a known refusal before publishing the route and model settings below.

## 2. Build and publish the demo images

Build both Dockerfiles from the same release revision as the workshop content. Choose the target cluster node architecture and two Quay repositories you can publish to.

```bash
release_tag=$(git rev-parse --short HEAD)
frontend_image="quay.io/<organization>/ai-safety-frontend:${release_tag}"
backend_image="quay.io/<organization>/ai-safety-backend:${release_tag}"

docker buildx build --platform linux/amd64 --push -t "$frontend_image" demo/frontend
docker buildx build --platform linux/amd64 --push -t "$backend_image" -f demo/Dockerfile.backend .
```

For private images, create an image pull Secret in the demo namespace and reference it in the chart through `imagePullSecrets`. Test both pulls before provisioning participants.

## 3. Deploy the demo for a participant

The installer discovers the API, OAuth issuer, and ingress domain. It registers one OpenShift `OAuthClient` with the exact callback for the participant's app and creates or reuses that client's Secret in the participant project. Run it as a cluster operator.

Prepare a values file with the published image digests and the participant's model settings. This example uses an existing MaaS subscription.

```yaml
images:
  frontend: quay.io/rh-ee-hyochoi/ai-safety-frontend@sha256:b2f37c2e722d9da4875e2560add666c7d8e04e8a9c7796a94082dec819cabc63
  backend: quay.io/rh-ee-hyochoi/ai-safety-backend@sha256:bd57204ce89f44fb011c73334987445c8057be9e733b5a7f2a7d40dff67daacb
modelService: user2/redhataigemma-4-e4b-it
modelMaaSSubscription: workshop-gemma4-premium
caConfigMap: kube-root-ca.crt
setup:
  pizzaModelURL: https://model.apps.example.invalid/v1/chat/completions
  pizzaModel: served-pizza-model-id
  pizzaModelAuth: token
  guardrailsRoute: https://guardrails.apps.example.invalid
  guardrailsModel: served-guardrails-model-id
  guardrailsSafetyModel: llama-31-nemotron-safety-guard
```

The demo uses the participant's OpenShift identity to request a short-lived MaaS key. For a dedicated token-based model endpoint, omit `modelService` and provide a `workshop-model` Secret in the participant's demo project with `PIZZA_MODEL_URL`, `PIZZA_MODEL`, and that participant's `PIZZA_MODEL_TOKEN`. Use a participant-scoped serving credential.

The `setup` values publish the link and connection settings in the participant's project. Use `pizzaModelAuth: none` for an unauthenticated endpoint. For `token`, the participant enters a personal API key at the hidden Setup prompt. Use a NeMo route that accepts participant OpenShift credentials. If the OAuth issuer or API uses an internal CA, set `caConfigMap` to a ConfigMap with the trusted bundle at key `ca.crt`.

```bash
bash scripts/deploy-workshop-demo.sh user2 workshop-values.yaml
```

Verify the two Deployments, the exact image digests, the admitted Route, and the OpenShell gateway.

```bash
oc -n user2 get deploy/demo-app deploy/backend
oc -n user2 get route/demo-app \
  -o 'custom-columns=NAME:.metadata.name,HOST:.spec.host,TLS:.spec.tls.termination,ADMITTED:.status.ingress[0].conditions[0].status'
oc -n pizza-shell-user2 get statefulset/openshell pod/openshell-0
oc -n user2 get deploy/demo-app deploy/backend \
  -o 'custom-columns=NAME:.metadata.name,IMAGE:.spec.template.spec.containers[*].image'
```

![OpenShift Web Terminal showing both demo Deployments ready, the admitted HTTPS Route, and the OpenShell gateway running](../content/modules/ROOT/assets/images/setup-user2-demo-deployment.png)

The chart binds the participant to the two assigned namespaces for the required workshop operations. The backend uses the participant's OpenShift OAuth token, and the Web Terminal uses the signed-in user's permissions.

Open the Route with the assigned participant account. Verify Modules 1–7, the observed decisions in the participant's OpenShell namespace, and cleanup after *Start over*. The app keeps runs and sessions in memory in a single backend replica. A rollout resets app sessions and run state. If a sign-in was interrupted, return to the app's Route so OpenShift can reuse the existing browser SSO session.

## 4. Prepare the participant Workbenches

Use Field Source to provision a Ready JupyterLab Workbench in each participant's project named for their OpenShift username. The participant must be able to read the Notebook and its StatefulSet and run `oc exec` in their own Workbench. Use the standard Workbench volume at `/opt/app-root/src` and allow outbound HTTPS to the release and package sources, the cluster API, and the workshop routes.

Test the [Setup page](../content/modules/ROOT/pages/setup.adoc) from the participant's OpenShift Web Terminal. It loads the Setup ConfigMap from the participant project, provisions the checkout and kernel, validates the endpoints, and saves the existing CLI session in the private Workbench checkout. For a shared deployment, set `WORKSHOP_SETUP_NAMESPACE` to the release namespace.

## 5. Deploy the Showroom

Use a Git branch or tag that includes the workshop pages and Setup scripts. Set `workshop-ref` in `content/antora.yml` to match the branch or tag specified in `WORKSHOPS`. The Field Source script fetches it with `git clone --branch`. Run the [Field Source deploy-showroom.sh script](https://github.com/jingggg-wenn/rhoai-field-source-setup-guide/blob/main/scripts/workshop-prep/deploy-showroom.sh) as the workshop operator from the prepared target cluster.

```bash
export SITE_TITLE='AI Safety on Red Hat AI'
export WORKSHOPS='ai-safety|https://github.com/hyogrin/rhoai-ai-safety-workshop.git|<release-branch-or-tag>|content|Agent Safety'
export EXTRA_TABS='Demo App|https://demo-app-user2.apps.example.invalid|true'
export WORKSHOP_USERS='user2'

bash /path/to/rhoai-field-source-setup-guide/scripts/workshop-prep/deploy-showroom.sh
```

The installer discovers participant accounts and attaches Workbenches from their project namespaces. See its usage instructions for explicit account selection. In the published participant links, check both Showroom topics, the inline Workbench, and the external Demo App tab. Open the demo in its own tab so OpenShift SSO runs in a top-level browser navigation.

To preview the content separately, run `npx --yes --package @antora/cli@3.2.3 --package @antora/site-generator@3.2.3 antora --log-failure-level warn default-site.yml` from the repository root. The preview is written to `site/`.
