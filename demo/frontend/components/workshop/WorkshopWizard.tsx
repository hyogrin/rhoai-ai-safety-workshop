"use client";

import { useEffect, useState } from "react";
import { ActionPanel } from "@/components/workshop/ActionPanel";
import { ArchitectureDiagram } from "@/components/workshop/architecture/ArchitectureDiagram";
import { DiagramIcon } from "@/components/workshop/architecture/DiagramIcon";
import { OrderStep } from "@/components/workshop/steps/OrderStep";
import { TaskVerificationPanel } from "@/components/workshop/steps/TaskVerificationPanel";
import { ApiError, getRun, resetRun, submitAction } from "@/lib/api";
import type { Action, ActionRequest, RunView } from "@/lib/api";
import { defaultLanguage, languageOptions, locales } from "@/lib/locales";
import type { Language } from "@/lib/locales";

const actionGroups: readonly (readonly Action[])[] = [
  ["draft", "approve_pizza", "simulate_hijack"],
  ["setup_sandbox"],
  ["check_network"],
  ["check_filesystem"],
  ["update_network"],
  ["grant_profile"],
];

export function WorkshopWizard() {
  const [language, setLanguage] = useState<Language>(defaultLanguage);
  const { workshop: copy, architecture } = locales[language];
  const errorLabels: Record<string, string> = copy.errors;
  const [run, setRun] = useState<RunView | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [connectionLost, setConnectionLost] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const poll = !run || !!run.running_action || run.resetting;

  useEffect(() => {
    document.documentElement.lang = language;
    document.title = `${copy.title} · ${copy.brand}`;
  }, [language, copy.title, copy.brand]);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number;

    async function readStatus() {
      try {
        const status = await getRun(controller.signal);
        if (controller.signal.aborted) return;
        setRun(status);
        setConnectionLost(false);
        if (status.running_action || status.resetting) {
          timer = window.setTimeout(readStatus, 900);
        }
      } catch {
        if (controller.signal.aborted) return;
        setConnectionLost(true);
        timer = window.setTimeout(readStatus, 2000);
      }
    }

    timer = window.setTimeout(readStatus, poll ? 400 : 0);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [poll, refresh]);

  async function send(request: () => Promise<RunView>, reset = false) {
    setSubmitting(true);
    setConflict(false);
    try {
      setRun(await request());
      setConnectionLost(false);
      if (reset) {
        setSelected(0);
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setConflict(true);
      } else {
        setConnectionLost(true);
      }
      setRefresh((value) => value + 1);
    } finally {
      setSubmitting(false);
    }
  }

  const nextAction = run?.next_action;
  const currentStep = nextAction
    ? actionGroups.findIndex((actions) => actions.includes(nextAction))
    : run
      ? actionGroups.length - 1
      : 0;
  const index = Math.min(selected ?? currentStep, currentStep);
  const step = copy.steps[index];
  const passed = actionGroups.map((actions) =>
    actions.every((action) =>
      run?.results.some((result) => result.action === action),
    ),
  );
  const finished = passed.filter(Boolean).length;
  const busy = submitting || !!run?.running_action || !!run?.resetting;
  const moduleAction = actionGroups[index][0];
  const delegated =
    moduleAction === "update_network" || moduleAction === "grant_profile";

  function selectStep(stepIndex: number) {
    setSelected(stepIndex);
    document.getElementById("active-step")?.scrollIntoView({ block: "start" });
  }

  function submit(request: ActionRequest) {
    setSelected(index);
    void send(() => submitAction(request));
  }

  return (
    <>
      <header className="top-bar">
        <div className="shell flex h-full items-center justify-between gap-3">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              <DiagramIcon name="pizza" />
            </span>
            <span>{copy.brand}</span>
          </div>
          <div
            className="language-switch"
            role="group"
            aria-label={copy.language}
          >
            {languageOptions.map(({ code, label }) => (
              <button
                key={code}
                type="button"
                lang={code}
                aria-pressed={language === code}
                onClick={() => setLanguage(code)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </header>

      <main className="shell workshop">
        <div className="intro">
          <div>
            <h1>{copy.title}</h1>
            <p>{copy.description}</p>
          </div>
          <button
            className="button-secondary reset-button"
            type="button"
            disabled={!run?.id || busy}
            onClick={() => void send(resetRun, true)}
          >
            {run?.resetting ? copy.resetting : copy.reset}
          </button>
        </div>

        {connectionLost && (
          <div className="notice" role="alert">
            <p>{copy.connectionError}</p>
            <button
              className="button-secondary"
              type="button"
              onClick={() => setRefresh((value) => value + 1)}
            >
              {copy.refresh}
            </button>
          </div>
        )}
        {conflict && (
          <p className="notice" role="alert">
            {copy.conflict}
          </p>
        )}
        {run && !run.environment_ready && (
          <p className="notice" role="status">
            {copy.setupRequired}
          </p>
        )}
        {run?.error && (
          <div className="notice" role="alert">
            <p>{errorLabels[run.error.code] ?? copy.errors.execution_failed}</p>
            {run.error.evidence && <code>{run.error.evidence}</code>}
          </div>
        )}
        {run?.resetting && (
          <p className="notice notice-neutral" role="status">
            {copy.resetting}
          </p>
        )}

        <div className="workspace">
          <nav className="stepper" aria-label={copy.progress}>
            <div className="stepper-header">
              <span>{copy.progress}</span>
              <span>
                {finished} / {actionGroups.length}
              </span>
            </div>
            <progress
              className="progress"
              aria-label={copy.progress}
              value={finished}
              max={actionGroups.length}
            />
            <ol>
              {copy.steps.map((entry, stepIndex) => {
                const status = passed[stepIndex]
                  ? "passed"
                  : stepIndex === currentStep
                    ? run?.running_action
                      ? "running"
                      : run?.error
                        ? "failed"
                        : "current"
                    : "waiting";
                return (
                  <li key={actionGroups[stepIndex][0]}>
                    <button
                      type="button"
                      className="step-link"
                      aria-current={index === stepIndex ? "step" : undefined}
                      disabled={stepIndex > currentStep}
                      onClick={() => selectStep(stepIndex)}
                    >
                      <span className="step-number">
                        {String(stepIndex).padStart(2, "0")}
                      </span>
                      <span className="step-label">
                        <span>{entry.shortTitle}</span>
                        <small>{copy.status[status]}</small>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ol>
          </nav>

          <section
            id="active-step"
            className="step-panel"
            aria-labelledby="step-title"
          >
            <div className="step-intro">
              <h2 id="step-title">{step.title}</h2>
              <p>{step.description}</p>
            </div>
            <ArchitectureDiagram
              key={index}
              copy={architecture}
              stage={index}
              run={run}
            />
            {!run && (
              <p className="text-sm text-muted" role="status">
                {copy.loading}
              </p>
            )}
            {run && index === 0 && (
              <OrderStep
                key={run.resetting ? "resetting" : "ready"}
                copy={copy}
                run={run}
                submitting={submitting || connectionLost}
                submit={submit}
              />
            )}
            {run &&
              index !== 0 &&
              actionGroups[index].map((action) => (
                <ActionPanel
                  key={action}
                  copy={copy}
                  action={action}
                  run={run}
                  submitting={submitting || connectionLost}
                  onRun={() => submit({ action })}
                />
              ))}
            {passed[index] && (
              <div className="step-footer">
                <p>{step.takeaway}</p>
                {index < actionGroups.length - 1 ? (
                  <button
                    className="button-primary"
                    type="button"
                    onClick={() => selectStep(index + 1)}
                  >
                    {copy.next} <span aria-hidden="true">→</span>
                  </button>
                ) : (
                  <span className="pill pill-passed" role="status">
                    {copy.complete}
                  </span>
                )}
              </div>
            )}
            {delegated && (
              <TaskVerificationPanel
                copy={copy.verification}
                completed={passed[index]}
                verification={
                  run?.results.find((result) => result.action === moduleAction)
                    ?.verification
                }
              />
            )}
          </section>
        </div>
      </main>
    </>
  );
}
