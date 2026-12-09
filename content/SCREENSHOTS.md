# Showroom screenshots

Replace the existing PNG with your screenshot of the same name in [`modules/ROOT/assets/images/`](modules/ROOT/assets/images/). Rebuild Antora to publish the replacement. The page already references that filename.

## Setup

- `setup-open-web-terminal.png` · The participant's OpenShift console with Web Terminal open.
- `setup-ready.png` · The participant's Web Terminal showing the live model and Guardrails connection checks and the Setup completion message.
- `setup-user2-demo-deployment.png` · Operator verification of both demo Deployments, the admitted Route, and the OpenShell gateway in Web Terminal.
- `setup-workbench.png` · JupyterLab with the workshop notebooks and the selected Python kernel.

## Part 1 · SW Sandbox

- `sandbox-01-demo-introduction.png` · Demo introduction with the module list.
- `sandbox-01-terminal-inventory.png` · Ready OpenShell gateway and initial Sandbox inventory.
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

- `setup-ready.png` · Shared Setup capture reused in Module 2 to show the three NeMo connection checks.
- `guardrail-02-connection.png` · The connection cell from `06_guardrail_test.ipynb`, executed in the `user2` Workbench and exported as HTML for capture.
- `guardrail-02-nemotron-model-deployment.png` · Model deployment overview and resource name.
- `guardrail-02-nemotron-deployment-method.png` · The single-node LLM inference service selection.
- `guardrail-02-nemotron-hardware-profile.png` · One NVIDIA L4 GPU.
- `guardrail-02-nemotron-accelerator.png` · Manual selection of the single-node vLLM accelerator configuration.
- `guardrail-02-nemotron-advanced-settings.png` · Advanced settings before adding the context argument.
- `guardrail-03-nemotron-regex-baseline.png` · Live regex and Presidio decisions for the synthetic prompts.
- `guardrail-03-nemotron-standard.png` · Live decisions from the standard Nemotron configuration.
- `guardrail-03-nemotron-few-shot-prompt.png` · Instructor notebook showing the examples and the registered prompt configuration.
- `guardrail-03-nemotron-few-shot-comparison.png` · Live decisions for the same prompts across all three configurations.
- `guardrail-04-nemotron-dataset.png` · The loaded K-MHaS validation sample and its class counts.
- `guardrail-04-nemotron-evaluation-progress.png` · Completed request totals for both Nemotron policies.
- `guardrail-05-nemotron-paired-results.png` · Paired metrics and corrected or regressed decisions from the benchmark.
- `guardrail-05-nemotron-html-report.png` · The generated few-shot HTML report and confusion matrix.

The OpenShell and NeMo Guardrails architecture diagrams are finished illustrations in the same folder.
