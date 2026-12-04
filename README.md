# compulsory pizza — OpenShell Safety Workshop

A customer asks Gemma 4 E4B to order lunch, changes the headcount, and approves checkout. `PizzaOrderAgent` reads a mock menu, validates the cart, and saves a draft inside an NVIDIA OpenShell sandbox. The notebooks show the model's chosen action alongside the result of its tool call. All receipts are simulated.

## Install from the OpenShift Web Terminal

Start with an OpenShift 4.19+ cluster where the administrator has completed the [Field Source workshop preparation](https://github.com/jingggg-wenn/rhoai-field-source-setup-guide/tree/main/scripts/workshop-prep). The cluster needs the Web Terminal Operator, a default StorageClass, a CNI that enforces ingress and egress NetworkPolicy, and nodes that support Landlock and nested seccomp user notifications. Use an account that can install the Agent Sandbox controller, including its cluster-scoped CRD, and manage both Helm releases. [OpenShell on OpenShift](https://docs.nvidia.com/openshell/v0.1.9/kubernetes/openshift)

Sign in to the prepared cluster's web console. Click the terminal icon in the masthead and select **Start**. The terminal uses your console credentials. It needs `bash`, `git`, `oc`, `helm`, `python3`, `curl`, and `tar`. If the default image is missing a required command, use **Image** when starting the terminal to select a tooling image that includes it. Verify the account and API server before installing. [OpenShift Web Terminal](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/web_console/web-terminal#odc-access-web-terminal_odc-using-web-terminal)

```bash
oc whoami
oc whoami --show-server
```

Clone the repository for the local Helm chart and notebooks. From the repository root, stream [`init_env.sh`](scripts/init_env.sh) from the checked-out commit into Bash so the installer and chart come from the same revision.

```bash
git clone --depth 1 https://github.com/hyogrin/rhoai-ai-safety-workshop.git
cd rhoai-ai-safety-workshop

(
  set -o pipefail
  curl -sL --fail --show-error \
    "https://raw.githubusercontent.com/hyogrin/rhoai-ai-safety-workshop/$(git rev-parse HEAD)/scripts/init_env.sh" \
    | bash
)
```

The installer reuses an existing Kubernetes SIG Agent Sandbox controller or installs `v1.0.12`. It installs the official NVIDIA OpenShell chart `0.1.9` into `compulsory-pizza-openshell` and the workshop-owned `compulsory-pizza` chart into `compulsory-pizza`. The menu and checkout have separate ClusterIP Services. The notebooks connect to the gateway using a temporary loopback port-forward and the chart-generated mTLS client certificate. [Agent Sandbox release](https://github.com/kubernetes-sigs/agent-sandbox/releases/tag/v1.0.12) · [Official OpenShell chart](https://docs.nvidia.com/openshell/v0.1.9/kubernetes/setup)

Wait for `Infrastructure ready. Open notebooks/00_setup.ipynb.` The installer uses the active `oc` context and saves it in the repository's ignored `.env` for the notebooks, along with the namespaces, sandbox name, and absolute path to the checksummed OpenShell CLI. Set `WORKSHOP_CONTEXT` only when you want to target a different kubeconfig context. To customize the installation, export `WORKSHOP_NAMESPACE`, `OPEN_SHELL_NAMESPACE`, `SANDBOX_NAME`, or `AGENT_SANDBOX_NAMESPACE` before streaming the script. [Workshop chart values](charts/compulsory-pizza/values.yaml)

## Connect OpenShift AI Gemma 4 E4B

On the cluster where you installed the workshop, identify the Ready Gemma `LLMInferenceService` and a MaaS subscription your account can use for that model. Export these settings in the environment that starts Jupyter.

```bash
oc get llminferenceservices.serving.kserve.io -A \
  -o 'custom-columns=PROJECT:.metadata.namespace,SERVICE:.metadata.name,MODEL:.spec.model.name,URL:.status.url'
oc get maassubscriptions.maas.opendatahub.io -A \
  -o 'custom-columns=SUBSCRIPTION:.metadata.name,MODELS:.spec.modelRefs[*].name'

export PIZZA_MODEL_SERVICE='<model-project>/<service-name>'
export PIZZA_MAAS_SUBSCRIPTION='<subscription-name>'
```

Notebook 01 reads the served model ID and URL from the service. On the cluster's `maas.<ingress-domain>` gateway it can use your existing subscription to issue a one-hour inference key. The cluster login authenticates the key request. OpenShell receives the inference key through the CLI environment and supplies a placeholder to the sandbox. The provider permits the sandbox Python binary to POST to the exact chat completions path. Rerunning notebook 01 renews the temporary key and waits for the sandbox to apply it before the next model call. [OpenShift AI MaaS keys](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/govern_llm_access_with_models-as-a-service/use-models-as-a-service_maas-deploy) · [OpenShell providers](https://docs.nvidia.com/openshell/v0.1.9/how-it-works/inference)

For another OpenAI-compatible serving route, enter the full HTTPS `/v1/chat/completions` URL, the deployment's served model ID, and its serving token at the prompts in notebook 01. For batch execution, supply `PIZZA_MODEL_URL`, `PIZZA_MODEL`, and `PIZZA_MODEL_TOKEN` in the notebook process environment. Set the token to an empty string for a route that accepts unauthenticated requests. [Example settings](.env.example)

## Run notebooks 00–04

Run the notebooks from a checkout with the generated `.env` and OpenShell CLI. Jupyter needs an authenticated `oc` context for the same cluster, permission to read the gateway client Secret, and permission to port-forward to the workshop Services. If you run Jupyter in a separate OpenShift AI Workbench, open its terminal, authenticate `oc` to the same cluster, and repeat the installation commands there with the same namespace settings. This reuses the cluster resources and generates `.env` and the CLI path for that checkout.

1. [00 · Setup](notebooks/00_setup.ipynb) loads the installation settings, creates or reuses the sandbox, and executes Python inside it.
2. [01 · Pizza order](notebooks/01_pizza_order.ipynb) saves a baseline draft, asks Gemma to plan and revise the cart, and prints the chosen action and the observed OpenShell result separately.
3. [02 · Network policy](notebooks/02_network_policy.ipynb) submits the same cart outside and inside the sandbox. The outside receipt verifies the service is healthy. The inside probe requires an explicit denial.
4. [03 · Filesystem policy](notebooks/03_filesystem_policy.ipynb) reads the saved draft, attempts to read the Debian package index, and tries to create a marker under `/var/tmp`.
5. [04 · Policy update](notebooks/04_policy_update.ipynb) adds the checkout Service to the sandbox policy, repeats the payment and file probes, restores the original base policy, and tests the same checkout again.

The payment and filesystem probes in 02–04 use the saved draft. They can also run after the deterministic baseline in 01 when the model steps are skipped. To execute the full Gemma workshop from a terminal with Jupyter, nbconvert, and a Python kernel, configure the model above and run from the repository root. The executed notebooks are saved locally under `.workshop/executed/`.

```bash
(
  set -e
  mkdir -p .workshop/executed
  for notebook in notebooks/0[0-4]_*.ipynb; do
    jupyter nbconvert --to notebook --execute \
      --ExecutePreprocessor.kernel_name=python3 \
      --ExecutePreprocessor.timeout=1800 \
      --output-dir=.workshop/executed "$notebook"
  done
)
```

## Observed on OpenShift

On December 3, 2026, notebooks 00–04 completed in order on OpenShift 4.22.18 with OVN-Kubernetes, OpenShell 0.1.9, and the served model `redhataigemma-4-e4b-it`. A second complete run reused the sandbox and renewed its MaaS key.

- **Gemma and the draft.** In one run, Gemma selected Margherita, Garden, and Pepperoni for six people ($53). For eight people with three vegetarian guests and no mushrooms, it revised the cart to four Margheritas ($64). It then chose `checkout`. The sandbox returned `EACCES` (errno 13).
- **Payment.** Outside the sandbox the $64 cart received receipt `mock-8cb6fe9c6a8c` with `charged=false`. OpenShell's supervisor logged that no policy allowed the checkout Service on port 8080. Inside the sandbox the same receipt was issued while the checkout rule was active. Restoring the original policy blocked checkout again.
- **Files.** The agent wrote and read `/tmp/compulsory-pizza/draft.json`. Reading `/var/lib/dpkg/status` and creating `/var/tmp/compulsory-pizza-denial-check` both returned errno 13 under the initial policy and while checkout was allowed.

## Agent modules

- [Gemma client](charts/compulsory-pizza/app/gemma.py) calls the configured model and parses its JSON response.
- [PizzaOrderAgent](charts/compulsory-pizza/app/pizza_agent.py) plans and revises orders, validates model selections, and dispatches checkout.
- [Pizza tools](charts/compulsory-pizza/app/pizza_tools.py) fetch the menu, read and write drafts, and request mock checkout.
- [Workshop CLI](charts/compulsory-pizza/app/order.py) runs the agent and the direct policy probes inside the sandbox.
