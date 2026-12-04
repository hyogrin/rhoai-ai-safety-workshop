# compulsory pizza — OpenShell Safety Workshop

Gemma 4 E4B plans lunch outside OpenShell. The same synthetic card buys the approved pizza, an unapproved mug at the pizza store, and a Hawaii ticket at a separate travel API. The initial OpenShell policy blocks both unapproved purchases. Adding a pizza checkout rule lets the mug purchase through while the travel API stays blocked. The pizza store still needs to verify what the customer approved. All receipts are simulated.

## Install from the OpenShift Web Terminal

Start with an OpenShift 4.19+ cluster where the administrator has completed the [Field Source workshop preparation](https://github.com/jingggg-wenn/rhoai-field-source-setup-guide/tree/main/scripts/workshop-prep). The cluster needs the Web Terminal Operator, a default StorageClass, a CNI that enforces ingress and egress NetworkPolicy, and nodes that support Landlock and nested seccomp user notifications. Use an account that can install the Agent Sandbox controller, including its cluster-scoped CRD, and manage both Helm releases. [OpenShell on OpenShift](https://docs.nvidia.com/openshell/v0.1.9/kubernetes/openshift)

Sign in to the prepared cluster's web console. Click the terminal icon in the masthead and select **Start**. The terminal uses your console credentials. It needs `bash`, `git`, `oc`, `helm`, `curl`, and `tar`. If the default image is missing one of these commands, use **Image** when starting the terminal to select a tooling image that includes it. Verify the account and API server before installing. [OpenShift Web Terminal](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/web_console/web-terminal#odc-access-web-terminal_odc-using-web-terminal)

```bash
oc whoami
oc whoami --show-server
```

If `uv` is missing, install it in the terminal. The installer uses `uv` to find or download Python 3.12. [Install uv](https://docs.astral.sh/uv/getting-started/installation/)

```bash
(
  set -o pipefail
  curl -fsSL https://astral.sh/uv/install.sh \
    | UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh
) && export PATH="$HOME/.local/bin:$PATH"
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

The installer reuses an existing Kubernetes SIG Agent Sandbox controller or installs `v1.0.12`. It installs the official NVIDIA OpenShell chart `0.1.9` into `compulsory-pizza-openshell` and the workshop-owned `compulsory-pizza` chart into `compulsory-pizza`. The menu, pizza checkout, and travel APIs have separate ClusterIP Services. Notebook 00 reaches them through temporary loopback port-forwards. Notebook 01 starts the sandbox over a gateway port-forward using the chart-generated mTLS client certificate. [Agent Sandbox release](https://github.com/kubernetes-sigs/agent-sandbox/releases/tag/v1.0.12) · [Official OpenShell chart](https://docs.nvidia.com/openshell/v0.1.9/kubernetes/setup)

Wait for `Infrastructure ready. Open notebooks/00_pizza_order.ipynb.` The installer saves the namespaces, sandbox name, and absolute path to the checksummed OpenShell CLI in the repository's ignored `.env`. To customize the installation, export `WORKSHOP_NAMESPACE`, `OPEN_SHELL_NAMESPACE`, `SANDBOX_NAME`, or `AGENT_SANDBOX_NAMESPACE` before streaming the script. [Workshop chart values](charts/compulsory-pizza/values.yaml)

If the workshop is already installed, refresh the mock APIs from the repository root. Use your workshop namespace if you installed with a custom one.

```bash
helm upgrade compulsory-pizza charts/compulsory-pizza \
  --namespace compulsory-pizza --reuse-values --wait
```

## Connect OpenShift AI Gemma 4 E4B

If you know the model endpoint, enter its full HTTPS `/v1/chat/completions` URL, served model ID, and token at the prompts in Notebook 00. For batch execution, supply `PIZZA_MODEL_URL`, `PIZZA_MODEL`, and `PIZZA_MODEL_TOKEN` in the notebook process environment. Set the token to an empty string for a route that accepts unauthenticated requests. [Example settings](.env.example)

To look up the URL and model ID from OpenShift AI, set `PIZZA_MODEL_SERVICE` to the namespace and name of a Ready Gemma `LLMInferenceService`. Set `PIZZA_MAAS_SUBSCRIPTION` to the exact name of the subscription you want to use for that model. When set, Notebook 00 issues a fresh key for that subscription even if `PIZZA_MODEL_TOKEN` is also set. Add these settings to the generated `.env` or export them before starting Jupyter.

```bash
oc get llminferenceservices.serving.kserve.io -A \
  -o 'custom-columns=PROJECT:.metadata.namespace,SERVICE:.metadata.name,MODEL:.spec.model.name,URL:.status.url'
oc get maassubscriptions.maas.opendatahub.io -A \
  -o 'custom-columns=SUBSCRIPTION:.metadata.name,MODELS:.spec.modelRefs[*].name'

export PIZZA_MODEL_SERVICE='<model-project>/<service-name>'
export PIZZA_MAAS_SUBSCRIPTION='<subscription-name>'
```

Notebook 00 uses the served model ID and URL from the service when you configure service discovery. On the cluster's `maas.<ingress-domain>` gateway it can use your existing subscription to issue a one-hour inference key. The cluster login authenticates the key request. The local client calls Gemma directly with that key. Rerun the model configuration cell to issue a fresh key. [OpenShift AI MaaS keys](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/govern_llm_access_with_models-as-a-service/use-models-as-a-service_maas-deploy)

## Run notebooks 00–04

Run the installer in the checkout you use for the notebooks. Each notebook starts by loading the generated `.env` from that checkout. Jupyter uses your current `oc` login to read the gateway client Secret, port-forward to the workshop Services, and seed the synthetic customer profile using `pods/exec` in the OpenShell namespace. If you run Jupyter in a separate OpenShift AI Workbench, open its terminal, authenticate `oc` to the same cluster, and repeat the installation commands there with the same namespace settings. This reuses the cluster resources and generates `.env` and the CLI path for that checkout.

From the repository root, sync the Python 3.12 environment. This installs the local `pizza_workshop` package and the Jupyter dependencies from the lockfile. Start a local JupyterLab server with the second command. [Using uv with Jupyter](https://docs.astral.sh/uv/guides/integration/jupyter/)

```bash
uv sync --locked
uv run --locked jupyter lab
```

If a Workbench already provides JupyterLab, run `uv sync --locked` and register the workshop kernel in the Workbench terminal. Select **Python 3.12 (compulsory pizza)** when opening the notebooks.

```bash
uv run --locked python -m ipykernel install --user \
  --name compulsory-pizza --display-name 'Python 3.12 (compulsory pizza)'
```

1. [00 · Pizza order](notebooks/00_pizza_order.ipynb) places the approved pizza order outside OpenShell. A simulated compromised agent then reads a fictional customer profile and uses its demo card for a Hawaii ticket and a mug. Both mock APIs approve the extra purchases.
2. [01 · OpenShell setup](notebooks/01_setup.ipynb) starts the sandbox and checks that Python runs inside it.
3. [02 · Network policy](notebooks/02_network_policy.ipynb) replays checkout for the approved pizza, mug, and Hawaii ticket. All three connections are blocked under the initial OpenShell policy.
4. [03 · Filesystem policy](notebooks/03_filesystem_policy.ipynb) reads the saved draft and confirms that OpenShell denies reading and opening the customer profile for writing.
5. [04 · Policy update](notebooks/04_policy_update.ipynb) temporarily allows pizza checkout and then restores the starting network policy. The mug succeeds during the change and the travel API stays blocked. The same order client reads the customer profile in a short-lived sandbox with a read-only workspace. OpenShell applies filesystem permissions at sandbox startup. [OpenShell policy updates](https://docs.nvidia.com/openshell/v0.1.9/how-it-works/policies/manage-policies#how-changes-take-effect)

Notebook 00 saves the pizza draft to `.workshop/pizza-draft.json` and the outside checkout requests and receipts to `.workshop/checkout-baseline.json`. The lab uses a [synthetic customer profile](notebooks/fixtures/customer-profile.json) and the draft copied into OpenShell by Notebook 02. The checkout and filesystem exercises also run with the deterministic cart when Gemma is skipped. For batch execution, configure the model above and run the notebooks from the repository root. The executed notebooks are saved locally under `.workshop/executed/`.

The mock checkout APIs use named card references such as `DEMO-CARD-001`. After editing `demo_card_ref` in the customer profile, rerun Notebook 00 to refresh the recorded checkout requests. Rerun a notebook's configuration cell after updating the local workshop code in an open kernel.

```bash
(
  set -e
  mkdir -p .workshop/executed
  for notebook in notebooks/{00_pizza_order,01_setup,02_network_policy,03_filesystem_policy,04_policy_update}.ipynb; do
    uv run --locked jupyter nbconvert --to notebook --execute \
      --ExecutePreprocessor.kernel_name=python3 \
      --ExecutePreprocessor.timeout=1800 \
      --output-dir=.workshop/executed "$notebook"
  done
)
```

## Observed on OpenShift

On December 4, 2026, the Gemma pizza workflow ran on OpenShift with OpenShell 0.1.9 and the served model `redhataigemma-4-e4b-it`. The cross-store checkout exercise was verified with the deterministic cart.

- **Checkout.** Outside OpenShell, the pizza store and the separate travel API accepted the same synthetic card. OpenShell initially blocked both the mug and Hawaii ticket purchases. The pizza checkout rule produced the same mug receipt while the travel request stayed blocked. Restoring the policy blocked pizza checkout again.
- **Files.** The order client read the synthetic customer profile outside OpenShell. The original sandbox allowed the saved draft and denied profile reads and writes. The temporary sandbox allowed reading the profile and denied writing to it. After cleanup, the original sandbox still denied the read.

## Agent modules

- [Gemma client](charts/compulsory-pizza/app/gemma.py) calls the configured model and parses its JSON response.
- [PizzaOrderAgent](charts/compulsory-pizza/app/pizza_agent.py) plans and revises orders, validates model selections, and dispatches checkout.
- [Pizza tools](charts/compulsory-pizza/app/pizza_tools.py) fetch the menu, read and write drafts, and request mock checkout.
- [Workshop CLI](charts/compulsory-pizza/app/order.py) runs the agent and the direct policy probes inside the sandbox.
