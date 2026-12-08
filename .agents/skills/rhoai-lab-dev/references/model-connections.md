# Model connections and guardrail checks

- Follow the project's example environment file and existing client. Confirm the
  endpoint shape expected by that client. An OpenAI SDK base URL usually ends in
  `/v1`. A raw chat request uses the full `/v1/chat/completions` URL. Use the
  actual served model ID.
- For a direct endpoint, use its documented authentication mode. For a MaaS
  gateway that issues inference keys, use the configured subscription and the
  supported cluster authentication to request a key. Use the issued key for
  inference and refresh it when it expires. Keep chat, embedding, and safety
  model credentials scoped to their own endpoints.
- Reuse the lab's TLS configuration and keep certificate verification enabled
  by default. Use the deployment's CA bundle for endpoints with a private CA.
- When a lab relies on tool calling, send a representative tool request and
  check that the reply contains the expected `tool_calls` and valid arguments.
  A healthy route or text reply alone does not establish tool support.
- For NeMo Guardrails, check the generation model and the classification model
  separately and verify that each configured policy is reachable. Use a paired
  permitted input and expected refusal. Confirm the application-level result
  since a reachable route alone does not establish correct guardrail behavior.
  Keep dataset outputs and generated reports in the lab's run output directory.
