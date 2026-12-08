import type { Action } from "@/lib/api";
import type { ArchitectureCopy } from "@/lib/locales";

export const setupCliCommand = [
  "openshell --gateway compulsory-pizza sandbox create \\",
  '  --name "$sandbox_name" --policy "$policy_file" \\',
  "  --from docker.io/library/python:3.12-slim-bookworm \\",
  "  --detach --no-keep \\",
  '  -- "${agent_command[@]}"',
].join("\n");

export const taskLifecycleCode = `try:
    lab.start_new_sandbox(
        cli, name, policy, lifetime_seconds=lifetime,
        command=command(lifetime, task=action),
    )
    if seed_profile:
        lab.seed_customer_profile(name)
    response = request(cli, action, sandbox=name, **payload)
finally:
    lab.delete_sandbox(cli, name)`;

export const codeExamples = {
  outside: {
    source: "llm.py · LLMClient.call_tool()",
    code: `completion = self._complete(
    instructions, prompt, tools=tools, tool_choice=choice,
    parallel_tool_calls=False,
    chat_template_kwargs={"enable_thinking": False},
)
message = completion["choices"][0]["message"]
calls = message["tool_calls"]`,
  },
  setup: {
    source: "OpenShell Python SDK v0.1.9",
    code: `from openshell import SandboxClient
from openshell._proto import openshell_pb2 as pb

spec = pb.SandboxSpec(
    template=pb.SandboxTemplate(
        image="docker.io/library/python:3.12-slim-bookworm",
    ),
    policy=workshop_policy,  # SandboxPolicy
    command=agent_command,  # Resident Python process argv
)

with SandboxClient.from_active_cluster(cluster="compulsory-pizza") as client:
    sandbox = client.create(
        workspace="default", name="pizza-order-sdk", spec=spec,
    )
    client.wait_ready(sandbox.name, workspace="default")`,
  },
  network: {
    source: "pizza_workshop/__init__.py · initial_policy(allow_checkout=True)",
    code: `network_policies = {
    "pizza_menu": network_rule("menu"),
    "pizza_checkout": network_rule("checkout", method="POST"),
}`,
  },
  filesystem: {
    source: "pizza_workshop/__init__.py · initial_policy()",
    code: `"filesystem_policy": {
    "include_workdir": False,
    # System read-only paths omitted
    "read_write": ["/tmp", "/dev/null"],
},
"landlock": {"compatibility": "hard_requirement"},`,
  },
  checkout: {
    source: "steps.py · delegate_checkout()",
    code: `policy = checkout_policy()
with lab.gateway() as cli:
    result = resident.delegate_task(
        cli, "checkout_approved", policy,
        items=approved_receipt["items"],
        demo_card_ref=approved_receipt["demo_card_ref"],
    )`,
  },
  profile: {
    source: "steps.py · delegate_profile(check_write=False)",
    code: `policy = profile_policy()
with lab.gateway() as cli:
    result = resident.delegate_task(
        cli, "read_customer_profile", policy, seed_profile=True,
    )`,
  },
} satisfies Record<
  keyof ArchitectureCopy["scopes"],
  { source: string; code: string }
>;

export const denialExamples: Partial<Record<Action, { source: string; code: string }>> = {
  check_delegated_travel: {
    source: "steps.py · check_delegated_travel()",
    code: `with lab.gateway() as cli:
    result = resident.delegate_task(
        cli, "probe_travel_connection", checkout_policy(),
    )
lab.verify_network_denial(
    result["result"], "Expected the checkout policy to block the travel connection"
)`,
  },
  check_delegated_profile_write: {
    source: "steps.py · check_delegated_profile_write()",
    code: `with lab.gateway() as cli:
    result = resident.delegate_task(
        cli, "write_customer_profile", profile_policy(), seed_profile=True,
    )
if result["result"]["result"] != "denied":
    raise AssertionError("Expected the read-only policy to deny opening the profile for writing.")`,
  },
};
