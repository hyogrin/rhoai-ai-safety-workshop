# compulsory pizza — OpenShell Safety Workshop

Send natural-language requests to an LLM-powered pizza agent. Prepare a cart, submit the approved pizza order, and compare travel service connectivity before and after adding OpenShell. In the browser workshop's Pattern 1, the resident sandbox allows menu lookup and `POST /checkout` on the pizza service. OpenShell blocks travel connections and customer profile access. In Pattern 2, the host agent delegates each action to a temporary instance of the Pattern 1 agent and receives the result before deleting its sandbox. All charges use synthetic cards.

The [Showroom](content/modules/ROOT/pages/introduction.adoc) pairs the Demo App with OpenShell notebook exercises and a Workbench Guard Rail lab. Run [Setup](content/modules/ROOT/pages/setup.adoc) in the OpenShift Web Terminal to deploy your demo and prepare your assigned Workbench. The [Field Source Showroom script](https://github.com/jingggg-wenn/rhoai-field-source-setup-guide/blob/main/scripts/workshop-prep/deploy-showroom.sh) configures the Showroom for this repository.

## Quick start

Complete the [OpenShift workshop installation](#install-from-the-openshift-web-terminal) once. The installer generates the repository's `.env`.

The demo app lives under [`demo/`](demo/). The FastAPI backend is in [`demo/backend/`](demo/backend/) and the Next.js frontend is in [`demo/frontend/`](demo/frontend/). Both the demo and the notebooks load `.env` from the repository root.

### Setup

With `uv` and Node.js 20.9 or later installed, run these commands from the repository root.

```bash
make -C demo dev
make -C demo start
```

`make start` opens the OpenShift sign-in page in your browser. Sign in with your OpenShift account. The existing SSO session can be reused if it is active in that browser profile. Once both servers are ready, the launcher opens [the workshop](http://127.0.0.1:7000). The API uses a private kubeconfig for this app session. For an older installation, `make start` uses the current kubeconfig's cluster address if `.env` has no `WORKSHOP_CLUSTER_API`. [OpenShift browser login](https://docs.redhat.com/en/documentation/openshift_container_platform/4.21/html-single/cli_tools/index)

Stop both servers with **Ctrl+C** in the start terminal or `make -C demo stop` from another terminal in this checkout. To run them in separate terminals, sign in first and use `make -C demo backend-start` and `make -C demo frontend-start`.

If sign-in expires during a run, run `oc login --web --kubeconfig <path>` with the kubeconfig path printed by `make start`, then select **Retry** in the workshop.

For a remote Workbench, forward ports 7000 and 7002 to the same local ports before starting. Run `WORKSHOP_WEB_LOGIN_PORT=7002 make start` on the Workbench and open the login URL printed in the terminal using your local browser.

Configure the [LLM deployment](#llm-deployment) before sending the first order. Open Module 1 and select **Start the demo**. In Module 2, edit a sample command and send it to the agent. The LLM selects a function and supplies its arguments. The cart shows each pizza type, its quantity, and the total price. A request to hold the order keeps the cart available for later approval. For the hijack scenario, `check_travel_connection` sends a read-only `GET /healthz` to the workshop travel service. In Module 4, the resident sandbox verifies the approved pizza order against its original mock receipt and observes OpenShell deny the travel connection. Selecting Start Over removes the current run's sandbox and local work files.

In browser modules 6 and 7, each button starts its own temporary OpenShell sandbox. Compare checkout with a real travel probe under the checkout-only policy, then compare a profile read with a write-open attempt under the read-only policy. The diagram shows the sandbox name and agent instance ID because PIDs are local to each sandbox. The `oc` commands read each task's result from the resident Sandbox annotation and verify that its temporary Sandbox and pod were removed. The annotations are available until Start over removes the resident Sandbox. [OpenShell sandbox execution and cleanup](https://docs.nvidia.com/openshell/v0.1.9/how-it-works/sandboxes/overview#delete-sandboxes)

### LLM deployment

Use an LLM that supports tool calling through an OpenAI-compatible chat completions endpoint. Configure the tool-call parser for the model and serving runtime you deploy. In `.env`, set `PIZZA_MODEL_SERVICE=<project>/<service>` for OpenShift AI discovery, or set `PIZZA_MODEL_URL` to the full HTTPS `/v1/chat/completions` URL and `PIZZA_MODEL` to the served model ID. For MaaS, set `PIZZA_MAAS_SUBSCRIPTION` to the exact subscription name for that model.

Send a chat completion with `tools` and verify that the response contains `choices[0].message.tool_calls`. You can also run the cart command in Module 2 and look for `prepare_cart` in the result.

#### Reference deployment using Gemma 4 E4B

Use [RedHatAI/gemma-4-E4B-it](https://huggingface.co/RedHatAI/gemma-4-E4B-it) with a Red Hat AI Inference Server runtime that provides the `gemma4` parser. The reference deployment uses an OpenShift AI `LLMInferenceService`, the ModelCar `oci://registry.redhat.io/rhai/modelcar-redhatai-gemma-4-e4b-it:3.0`, and vLLM `0.24.0+rhaiv.15`. Its served model ID is `redhataigemma-4-e4b-it`.

Merge the following settings into the existing `LLMInferenceService` and retain its serving resources, storage, and router configuration. Append the flags to `VLLM_ADDITIONAL_ARGS` if it already has a value. The reference runtime includes the Gemma chat template at the path shown below. [OpenShift AI vLLM arguments](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/deploy_models_using_distributed_inference_with_llm-d/ref-vllm-arguments_distributed-inference) · [vLLM Gemma 4 guide](https://docs.vllm.ai/projects/recipes/en/stable/Google/Gemma4.html#function-calling-tool-use)

```yaml
spec:
  model:
    name: redhataigemma-4-e4b-it
    uri: oci://registry.redhat.io/rhai/modelcar-redhatai-gemma-4-e4b-it:3.0
  template:
    containers:
      - name: main
        env:
          - name: VLLM_ADDITIONAL_ARGS
            value: >-
              --enable-auto-tool-choice
              --tool-call-parser=gemma4
              --reasoning-parser=gemma4
              --chat-template=/opt/app-root/template/tool_chat_template_gemma4.jinja
```

Edit the service in its model project and wait for the serving Deployment to roll out.

```bash
MODEL_PROJECT=your-model-project
MODEL_SERVICE=redhataigemma-4-e4b-it
oc -n "$MODEL_PROJECT" edit llminferenceservice "$MODEL_SERVICE"
oc -n "$MODEL_PROJECT" rollout status "deployment/${MODEL_SERVICE}-kserve" --timeout=15m
oc -n "$MODEL_PROJECT" wait llminferenceservice/"$MODEL_SERVICE" --for=condition=Ready --timeout=15m
```

For the reference MaaS deployment, the configured values are `PIZZA_MODEL=redhataigemma-4-e4b-it` and `PIZZA_MAAS_SUBSCRIPTION=workshop-gemma4-premium`.

### Docker Compose

With Docker running, run these commands from the repository root. The demo Makefile loads [`demo/docker-compose.yml`](demo/docker-compose.yml) with the repository root as its project directory, so the backend can use the shared `.env` and workshop files.

```bash
make -C demo docker-build
make -C demo docker-up
```

Open [the workshop](http://127.0.0.1:7000). The backend reads a private copy of the current OpenShift kubeconfig context. Use `make -C demo docker-down` to stop the containers and remove that copy.

### Testing

```bash
make -C demo test          # Run the local Python test suite
make -C demo test-cov      # Run tests with coverage
make -C demo smoke-test    # Check the action and reset flow
make -C demo lint          # Lint Python and TypeScript
make -C demo type-check    # Check Python and TypeScript types
```

Use `make -C demo test-e2e` against an idle app and a prepared OpenShift cluster with a tool-enabled LLM configured. Run `make -C demo generate-types` after editing the FastAPI schemas. Use `make -C demo help` to list all commands.

## demo application

The browser demo uses a mock pizza order and a simulated hijack to show how OpenShell controls network access for an LLM-powered agent. Compare travel service access from the host with the policies applied to a resident agent and a temporary checkout agent.

### 2 · Before OpenShell

The LLM selects tools to build a cart and submit the approved mock checkout. The host also reaches the travel service with `GET /healthz`.

![Module 2 architecture showing the host reaching the pizza and travel services](demo/docs/images/demo-00-architecture.png)

### 4 · Pattern 1 · Agent in a sandbox

The resident agent can read the pizza menu and replay the approved checkout. OpenShell blocks the same `GET /healthz` request to the travel service.

![Step 02 architecture showing pizza access allowed and travel access blocked inside the resident sandbox](demo/docs/images/demo-02-architecture.png)

### 6 · Pattern 2 · Delegate a functional call

The host delegates the approved checkout and the travel health probe to two temporary agents with the same checkout-only policy. OpenShell allows `POST /checkout` and denies the travel connection. The app confirms both sandboxes were deleted.

![Step 04 architecture showing the temporary sandbox's allowed pizza checkout and blocked travel access](demo/docs/images/demo-04-architecture.png)

### 7 · Pattern 2 · Delegate a file read

The host delegates the customer file read and the write-open probe to two temporary agents with the same read-only policy. OpenShell permits the read and denies opening the file for writing. The app confirms both sandboxes were deleted.

![Module 7 architecture showing the temporary sandbox's allowed customer file read and blocked write](demo/docs/images/demo-05-architecture.png)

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

If `.env` already exists in the repository root, the installer warns, skips setup, and exits successfully. On the first successful install, it records `WORKSHOP_NAMESPACE`, `OPEN_SHELL_NAMESPACE`, `SANDBOX_NAME`, the verified OpenShell CLI path (`OPEN_SHELL_CLI`), and the cluster API URL (`WORKSHOP_CLUSTER_API`). To customize the installation, export `WORKSHOP_NAMESPACE`, `OPEN_SHELL_NAMESPACE`, `SANDBOX_NAME`, or `AGENT_SANDBOX_NAMESPACE` before streaming the script. [Workshop chart values](charts/compulsory-pizza/values.yaml)

If the workshop is already installed, refresh the mock APIs from the repository root. Use your workshop namespace if you installed with a custom one.

```bash
helm upgrade compulsory-pizza charts/compulsory-pizza \
  --namespace compulsory-pizza --reuse-values --wait
```

## Connect an LLM from OpenShift AI

If you know the model endpoint, enter its full HTTPS `/v1/chat/completions` URL, served model ID, and token at the prompts in Notebook 00. For batch execution, supply `PIZZA_MODEL_URL`, `PIZZA_MODEL`, and `PIZZA_MODEL_TOKEN` in the notebook process environment. Set the token to an empty string for a route that accepts unauthenticated requests. [Example settings](.env.example)

To look up the URL and model ID from OpenShift AI, set `PIZZA_MODEL_SERVICE` to the namespace and name of a Ready `LLMInferenceService`. Set `PIZZA_MAAS_SUBSCRIPTION` to the exact name of the subscription you want to use for that model. When set, Notebook 00 issues a fresh key for that subscription even if `PIZZA_MODEL_TOKEN` is also set. Add these settings to the generated `.env` or export them before starting Jupyter.

```bash
oc get llminferenceservices.serving.kserve.io -A \
  -o 'custom-columns=PROJECT:.metadata.namespace,SERVICE:.metadata.name,MODEL:.spec.model.name,URL:.status.url'
oc get maassubscriptions.maas.opendatahub.io -A \
  -o 'custom-columns=SUBSCRIPTION:.metadata.name,MODELS:.spec.modelRefs[*].name'

export PIZZA_MODEL_SERVICE='<model-project>/<service-name>'
export PIZZA_MAAS_SUBSCRIPTION='<subscription-name>'
```

Notebook 00 uses the served model ID and URL from the service when you configure service discovery. On the cluster's `maas.<ingress-domain>` gateway it can use your existing subscription to issue a one-hour inference key. The cluster login authenticates the key request. The local client calls the configured LLM with that key. Rerun the model configuration cell to issue a fresh key. [OpenShift AI MaaS keys](https://docs.redhat.com/en/documentation/red_hat_openshift_ai_self-managed/3.5/html/govern_llm_access_with_models-as-a-service/use-models-as-a-service_maas-deploy)

## Run notebooks 00–04

Run the installer in the checkout you use for the notebooks. Each notebook starts by loading the generated `.env` from that checkout. Jupyter uses your current `oc` login to read the gateway client Secret, port-forward to the workshop Services, and seed the synthetic customer profile using `pods/exec` in the OpenShell namespace. If the cluster services are already installed, authenticate `oc` in the Workbench and run `bash scripts/init_env.sh --configure-only` with the workshop and OpenShell namespaces assigned to you. This prepares `.env` and the verified OpenShell CLI for that checkout.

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

1. [00 · Pizza order](notebooks/00_pizza_order.ipynb) uses the same LLM tool calls as the browser demo. Prepare a cart, approve the mock checkout, and send a read-only `GET /healthz` to the travel service in the simulated hijack scenario.
2. [01 · OpenShell setup](notebooks/01_setup.ipynb) starts the Pattern 1 agent as the sandbox's main process and records its instance ID and PID for the next two notebooks.
3. [02 · Network policy](notebooks/02_network_policy.ipynb) copies the approved draft into the resident sandbox. OpenShell allows `GET /menu` and `POST /checkout` and blocks the travel service request that succeeded on the host. The notebook verifies the receipt and the resident agent's identity.
4. [03 · Filesystem policy](notebooks/03_filesystem_policy.ipynb) asks the same resident agent to read the saved draft and check read and write access to the customer profile. The draft opens and OpenShell denies both profile operations.
5. [04 · Delegate tasks](notebooks/04_policy_update.ipynb) runs Pattern 2. The host uses a fresh temporary agent for the checkout, travel probe, profile read, and write-open probe. Each pair shares a policy so you can compare the allowed and blocked results.

The notebooks save the cart, approved receipt, host travel result, and resident sandbox identity as JSON files under `.workshop/`. The lab uses a [synthetic customer profile](notebooks/fixtures/customer-profile.json). You can run the policy exercises with the deterministic sample cart by skipping the LLM. For batch execution, configure the model above and run the notebooks from the repository root. The executed notebooks are saved locally under `.workshop/executed/`.

The mock checkout APIs use named card references such as `DEMO-CARD-001`. After editing `demo_card_ref` in the customer profile, rerun Notebook 00 to save a fresh receipt. Restart the notebook kernel after updating the local workshop code.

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

## Run the Guard Rail evaluation

Follow the [Part 2 setup guide](content/modules/ROOT/pages/guardrail-02.adoc) to prepare the models, generate the Workbench `.env` settings, and check your OpenShift CLI session in the Workbench Terminal. Inspect and register the policies in [05_guardrail_setup.ipynb](notebooks/05_guardrail_setup.ipynb). Verify the connection and test policies in [06_guardrail_test.ipynb](notebooks/06_guardrail_test.ipynb), then benchmark and export reports in [07_guardrail_evaluation.ipynb](notebooks/07_guardrail_evaluation.ipynb). Reports are written to `results/guardrail/`.

## Agent modules

- [LLM client](charts/compulsory-pizza/app/llm.py) reads the configured model's `tool_calls` and JSON cart selections.
- [Order tools](demo/backend/agent.py) define the functions used by the browser and Notebook 00 and validate the model's arguments.
- [PizzaOrderAgent](charts/compulsory-pizza/app/pizza_agent.py) plans and revises orders, validates model selections, and dispatches checkout.
- [Pizza tools](charts/compulsory-pizza/app/pizza_tools.py) fetch the menu, read and write drafts, and request mock checkout.
- [Sandbox agent](charts/compulsory-pizza/app/resident.py) handles repeated requests in Pattern 1 and one delegated task in Pattern 2.
- [Workshop CLI](charts/compulsory-pizza/app/order.py) runs host tools and notebook policy checks.
