# Showroom screenshots

Replace the existing PNG with your screenshot of the same name in [`modules/ROOT/assets/images/`](modules/ROOT/assets/images/). Rebuild Antora to publish the replacement. The page already references that filename.

## Setup

- `setup-open-web-terminal.png` · The participant's OpenShift console with Web Terminal open.
- `setup/img-pizza-deployment.png` · Setup script output in Web Terminal ending with `Setup complete` and the Demo App URL.
- `setup/img-verify-deployments.png` · Step 2.4 verification command output showing the five workshop Deployments, the `demo-app` Route, and the `openshell` StatefulSet.
- `setup-workbench.png` · JupyterLab with the workshop notebooks and the selected Python kernel.

## Part 1 · SW Sandbox

- `img-openshellgateway.png` · Ready OpenShell gateway and initial Sandbox inventory.
- `img-pizzaagent-startflow.png` · Demo introduction with the module list and the Start the demo button highlighted.
- `sandbox-02-build-cart.png` · Cart request, LLM tool call, and returned cart.
- `sandbox-02-approved-checkout.png` · Approved checkout tool call and mock receipt.
- `sandbox-02-travel-probe.png` · Host travel probe and its allowed result.
- `sandbox-02-terminal-host-baseline.png` · Mock checkout access log and Sandbox inventory before the resident starts.
- `sandbox-03-resident-ready.png` · Resident sandbox readiness, name, and agent identity.
- `sandbox-03-terminal-resident-ready.png` · The live Sandbox Ready condition and the running workload Pod.
- `sandbox-04-network-results.png` · Network requests, matching receipts, and blocked travel connection.
- `sandbox-04-terminal-network-evidence.png` · Allowed menu and checkout requests, matching receipts, and the blocked travel request.
- `sandbox-05-filesystem-results.png` · Draft read and blocked customer profile operations.
- `sandbox-05-terminal-filesystem-evidence.png` · Allowed draft read and permission errors for both profile operations.
- `sandbox-06-checkout-result.png` · Temporary checkout input, receipt, and sandbox deletion result.
- `sandbox-06-travel-denied.png` · Blocked travel health request from a fresh checkout sandbox.
- `sandbox-06-terminal-checkout-evidence.png` · Checkout and travel outcomes and confirmation that both temporary Sandboxes and Pods were removed.
- `sandbox-07-profile-result.png` · Allowed profile read and sandbox deletion result.
- `sandbox-07-write-denied.png` · Blocked write-open attempt and its filesystem error.
- `sandbox-07-terminal-profile-evidence.png` · Profile read and write outcomes and confirmation that both temporary Sandboxes and Pods were removed.

The live Playwright run writes the Demo App captures into its test results. The `terminal` images come from the OpenShift Web Terminal.

## Part 2 · Nemotron Safety Guard

- `guardrail-02-policy-registration.png` · The registration and rollout cells from `05_guardrail_setup.ipynb`, executed after signing in from the `user2` Workbench and exported as HTML for capture.
- `guardrail-02-connection.png` · The connection cell from `06_guardrail_test.ipynb`, executed in the `user2` Workbench and exported as HTML for capture.
- `guardrails/img-guardrails-baseline-response.png` · Notebook 06 regex baseline cell with the four results highlighted: benign and neutral Korean replied, fictional email blocked, Korean abuse replied.
- `guardrails/img-nemotron-model-deployment-1.png` · Completed Model deployment page with the resource name, deployment method, hardware profile, accelerator preset, replica count, and Next highlighted.
- `guardrail-02-nemotron-deployment-method.png` · The single-node LLM inference service selection.
- `guardrail-02-nemotron-hardware-profile.png` · One NVIDIA L4 GPU.
- `guardrail-02-nemotron-accelerator.png` · Manual selection of the single-node vLLM accelerator configuration.
- `guardrails/img-nemotron-model-deployment.png` · Completed advanced settings with the availability options unchecked, token authentication selected, and `--max-model-len=8192` entered.
- `guardrail-03-nemotron-standard.png` · Live decisions from the standard Nemotron configuration.
- `guardrail-03-nemotron-few-shot-prompt.png` · The notebook's local preview of the two labeled Korean examples before policy registration.
- `guardrails/img-guardrails-response-comparison.png` · Notebook 06 comparison cell with the few-shot results and the regex, standard, and few-shot decisions for all four inputs highlighted.
- `guardrails/img-guardrails-K-MHaS.png` · The loaded K-MHaS validation sample and its class counts (200 rows: 82 hate speech, 118 not hate speech).
- `guardrail-04-nemotron-evaluation-progress.png` · Completed request totals for both Nemotron policies.
- `guardrail-05-nemotron-paired-results.png` · Paired metrics and corrected or regressed decisions from the benchmark.
- `guardrail-05-nemotron-html-report.png` · The generated few-shot HTML report and confusion matrix.

The OpenShell and NeMo Guardrails architecture diagrams are finished illustrations in the same folder.
