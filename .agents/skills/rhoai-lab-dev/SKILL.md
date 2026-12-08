---
name: rhoai-lab-dev
description: >-
  Develop Red Hat OpenShift AI (RHOAI) hands-on labs and workshops. Use when
  adding or revising Jupyter exercises, OpenShift setup and deployment,
  a lab's companion demo, Showroom/Antora participant content, or model and
  guardrail evaluation. Apply to lab-specific changes that connect these surfaces.
---

# RHOAI Lab Development

Start with the repository's `AGENTS.md`, README, and the affected exercise or participant page.
If the repository has `docs/workshop-development.md`, read it for entry points, verification
commands, and release conventions. Preserve the path a first-time participant follows
and identify the observable result before editing the implementation.

## Implement the participant flow

- Put repeatable OpenShift setup in the existing installer, Helm chart, manifests, or
  provisioning notebook that owns the resource. Capture useful live fixes there.
  Keep administrator prerequisites in the operator guide and participant steps runnable
  with the participant's assigned permissions. Preserve a notebook-only setup flow where
  the lab already uses one.
- If notebooks and a demo perform the same action, put its behavior and verification in
  the shared library or CLI they call. Keep notebook cells focused on the exercise and
  demo code focused on interaction, progress, errors, and results. When a behavior
  changes, follow the affected call sites through to the participant instructions.
- Give each notebook cell one logical action and explain it briefly in the preceding
  Markdown. Follow the lab's numbering and language conventions. Keep source notebooks
  free of run outputs and put verification copies in the lab's run output directory.
- When changing a demo API, regenerate its client types using the project's command.
  Update affected UI strings, translations, diagrams, and tests. Update the Showroom
  page, navigation, and screenshots when the participant steps or evidence change.

## Setup, configuration, and reruns

- Use the project's configuration loader and example environment file. Resolve the
  project root as the existing scripts or package do so the same settings work from
  a terminal and a notebook. Keep discovered configuration, run state, and credentials
  in their existing locations. Never put live credentials in examples, notebook
  outputs, screenshots, or logs.
- Treat configured values as inputs. Where a step reuses a resource, check the target
  context, namespace, and live state relevant to the action. Preserve deliberate
  configure-only and skip modes. Persist discovered settings after the required checks
  pass so an interrupted setup can be retried.
- Use the installer or declarative update mechanism already in the lab. Scope run
  resources and cleanup to the participant. Make reruns safe after partial failures and
  verify temporary resources are cleaned up on both success and failure.
- Read [model connection guidance](references/model-connections.md) for endpoint,
  credential, tool-calling, and guardrail changes.

## Verify the affected surfaces

- Start with the project's local tests, notebook validation, schema generation,
  Helm rendering, or documentation preview as applicable. Use the documented
  versions and commands.
- For a policy demonstration, verify both the permitted case and the expected
  denial with synthetic inputs. Capture the observed result or policy evidence.
  Treat an unrelated service, authentication, or transport failure as a test failure.
  Check the lifecycle or cleanup promised to the participant.
- For a model comparison, reuse the same sample and evaluation settings across
  variants. Verify the connection and expected outcomes on a small sample before
  running the full evaluation. Record the model or configuration IDs and sample
  size with the results.
- For changes that need a prepared cluster, verify from the intended participant
  entry point with the intended identity. Report which checks were local and which
  used live services, including any unverified steps.
