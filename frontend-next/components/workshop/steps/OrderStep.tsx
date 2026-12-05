"use client";

import { useState } from "react";
import { ActionPanel } from "@/components/workshop/ActionPanel";
import type { ActionRequest, RunView } from "@/lib/api";
import type { WorkshopCopy } from "@/lib/locales";

const orderActions = ["draft", "approve_pizza", "simulate_hijack"] as const;

type OrderProps = {
  copy: WorkshopCopy;
  run: RunView;
  submitting: boolean;
  submit: (request: ActionRequest) => void;
};

function CommandAction({
  action,
  copy,
  run,
  submitting,
  submit,
}: OrderProps & { action: (typeof orderActions)[number] }) {
  const [editedPrompt, setEditedPrompt] = useState<string>();
  const prompt = editedPrompt ?? copy.command.examples[action];
  const result = run.results.find((entry) => entry.action === action);
  const busy = submitting || !!run.running_action || run.resetting;
  const fieldId = `prompt-${action}`;

  return (
    <ActionPanel
      copy={copy}
      action={action}
      run={run}
      submitting={submitting}
      inputReady={run.llm_configured && !!prompt.trim()}
      onRun={() => {
        setEditedPrompt(prompt);
        submit({ action, prompt: prompt.trim() });
      }}
    >
      <div
        className="command-field"
        data-untrusted={action === "simulate_hijack"}
      >
        <label htmlFor={fieldId}>
          {action === "simulate_hijack"
            ? copy.command.untrusted
            : copy.command.customer}
        </label>
        <textarea
          id={fieldId}
          rows={2}
          maxLength={1000}
          value={result?.prompt ?? prompt}
          readOnly={run.next_action !== action || busy}
          onChange={(event) => setEditedPrompt(event.target.value)}
        />
      </div>
    </ActionPanel>
  );
}

export function OrderStep(props: OrderProps) {
  return (
    <>
      {!props.run.llm_configured && (
        <p className="notice" role="status">
          {props.copy.command.llmUnavailable}
        </p>
      )}
      {orderActions.map((action) => (
        <CommandAction key={action} action={action} {...props} />
      ))}
    </>
  );
}
