# Develop the AI Safety workshop

Use the [project skill](../.agents/skills/rhoai-lab-dev/SKILL.md) for the common
workflow and the [README](../README.md) for local startup and notebook execution.
Use the [Field Source Showroom script](https://github.com/jingggg-wenn/rhoai-field-source-setup-guide/blob/main/scripts/workshop-prep/deploy-showroom.sh)
when configuring Showroom for a release.

## Change the shared exercise first

- OpenShell exercises start in [`src/pizza_workshop/steps.py`](../src/pizza_workshop/steps.py).
  The [notebooks](../notebooks/) and the [demo runner](../demo/backend/runner.py)
  use these steps. The [mock API and sandbox agent](../charts/compulsory-pizza/app/)
  are packaged with the compulsory pizza chart.
- Notebook 00 establishes the host cart, receipt, and travel baseline. Notebooks
  01–03 start and reuse the resident agent. Notebook 04 covers both temporary
  delegation exercises, which are Modules 6 and 7 in the browser. Match by
  exercise and expected evidence when updating the Showroom.
- The resident path checks the same agent instance and the same approved mock
  receipt. Each delegated request gets its own temporary sandbox, including
  the paired denial probe. Check the observed allow or deny result, the
  evidence recorded for the participant, and deletion of the temporary Sandbox
  and Pod. Check *Start over* separately for resident cleanup and reset.
- For demo changes, follow the [FastAPI schemas](../demo/backend/schemas.py)
  through to the [wizard](../demo/frontend/components/workshop/WorkshopWizard.tsx).
  Use `make -C demo generate-types` when the API contract changes. Follow the
  [frontend instructions](../demo/frontend/AGENTS.md). When shared copy changes,
  update the matching keys in the English, Korean, Japanese, and Simplified
  Chinese locale files. Check architecture diagrams and their copy if an
  exercise, action, or result changes.

## Keep operator setup and participant setup reproducible

- Field Source prepares shared infrastructure and assigned namespaces. The
  administrator runs [`setup_ai_safety_by_users.sh`](https://github.com/jingggg-wenn/rhoai-field-source-setup-guide/blob/main/scripts/workshop-prep/setup_ai_safety_by_users.sh)
  to install the locked Python dependencies and Jupyter kernel in each
  participant's existing `my-workbench`. The Showroom uses the standard Field
  Source setup with one Workbench per participant.
  [`scripts/init_env.sh`](../scripts/init_env.sh) is the developer installer
  and supports `--configure-only` for services already provisioned.
  [`scripts/deploy-workshop-demo.sh`](../scripts/deploy-workshop-demo.sh) and
  [`charts/workshop-demo/`](../charts/workshop-demo/) own the hosted demo,
  OAuth settings, participant mappings, and the optional Setup ConfigMap.
- The [participant Setup page](../content/modules/ROOT/pages/setup.adoc) runs
  [`scripts/setup-workshop.sh`](../scripts/setup-workshop.sh) in the Web Terminal.
  Export `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` together to configure a
  supplied endpoint. The backend takes these settings from its project Secret,
  and the Workbench receives the supplied key over standard input.
  The script deploys the participant's demo, clones the exercises into the assigned
  Workbench, and adds the workshop package to the prepared Python environment.
  [`setup-workbench.py`](../scripts/setup-workbench.py) saves settings and
  verifies the demo sign-in endpoint and any directly configured pizza model.
  Participants check their active CLI session in the Workbench Terminal before
  running notebooks that use the OpenShift API.
  For Part 2, [`generate-guardrails-env.sh`](../scripts/generate-guardrails-env.sh)
  reads model settings for the participant's `.env`. It supports a participant's
  own classifier deployment or the instructor's shared HTTPS endpoint. Participants
  inspect and register the policies in `05_guardrail_setup.ipynb` and then verify
  the NeMo connection from the Workbench.
  Confirm the cluster context and namespaces before authorized live changes.
  Verify first setup and rerun from a participant account when changing this path.
- Use [`.env.example`](../.env.example) for configuration names and
  placeholders. The root `.env` holds local connection settings.
  The `.workshop/` directory holds private session files and exercise evidence.
  Keep both out of Git. Verify login in the *SW Sandbox Demo* tab in Showroom and
  keep credentials and run state scoped to the participant.
- For Guard Rail work, follow the
  [operator setup path](../content/modules/ROOT/pages/guardrail-02.adoc) and
  [`05_guardrail_setup.ipynb`](../notebooks/05_guardrail_setup.ipynb).
  Participants verify the connection and test the policies in
  [06_guardrail_test.ipynb](../notebooks/06_guardrail_test.ipynb), then benchmark
  and export reports in [07_guardrail_evaluation.ipynb](../notebooks/07_guardrail_evaluation.ipynb).
  Reuse the helpers in [`src/pizza_workshop/`](../src/pizza_workshop/).
  Verify a normal response and an expected refusal before evaluating both
  Nemotron variants on the same K-MHaS sample. Keep reports in
  `results/guardrail/`.

## Preview and verify

- From the repository root, use `make -C demo dev` to install locked
  dependencies. Run `make -C demo test` and the relevant `lint` or
  `type-check` targets. The local `smoke-test` target checks the API flow
  with test doubles. Validate edited notebooks and save any executed copies
  under `.workshop/executed/` using the README procedure.
- For live Playwright verification, start an idle local app using
  `make -C demo start` with a prepared cluster and a tool-enabled model.
  Run `make -C demo test-e2e`. Set `WORKSHOP_TEST_URL` for a non-default
  local base URL. Use the [Setup page](../content/modules/ROOT/pages/setup.adoc)
  to verify the hosted deployment, sign-in, and Workbench with a participant account.
- Update the relevant [Showroom pages](../content/modules/ROOT/pages/) and
  [navigation](../content/modules/ROOT/nav.adoc). Follow the
  [screenshot inventory](../content/SCREENSHOTS.md) for capture sources and
  filenames. Regenerate affected screenshots from a verified run and remove
  any credentials or private identifiers before publishing.
- Build the Antora preview from the repository root. Review the affected
  pages, navigation, links, command blocks, and images in `site/`.

```bash
npx --yes --package @antora/cli@3.2.3 --package @antora/site-generator@3.2.3 \
  --package @antora/lunr-extension@1.0.0-alpha.13 \
  antora --log-failure-level warn default-site.yml
```

When releasing, use the same revision for the demo images, workshop content,
Setup script, and participant checkout. Set `workshop-ref` in
[`content/antora.yml`](../content/antora.yml) to the branch or tag used
by Showroom, and run the published Setup command to validate the release.
