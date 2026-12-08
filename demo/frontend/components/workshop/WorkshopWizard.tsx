"use client";

import { useEffect, useState } from "react";
import { ActionPanel } from "@/components/workshop/ActionPanel";
import { ArchitectureDiagram } from "@/components/workshop/architecture/ArchitectureDiagram";
import { DiagramIcon } from "@/components/workshop/architecture/DiagramIcon";
import { NetworkTestRequests } from "@/components/workshop/steps/NetworkTestRequests";
import { OrderStep } from "@/components/workshop/steps/OrderStep";
import { SandboxActionInput } from "@/components/workshop/steps/SandboxActionInput";
import { TaskVerificationPanel } from "@/components/workshop/steps/TaskVerificationPanel";
import {
  ApiError,
  getIdentity,
  getRun,
  resetRun,
  submitAction,
} from "@/lib/api";
import type { Action, ActionRequest, RunView } from "@/lib/api";
import { defaultLanguage, languageOptions, locales } from "@/lib/locales";
import type { Language } from "@/lib/locales";

const actionGroups: readonly (readonly Action[])[] = [
  ["draft", "approve_pizza", "simulate_hijack"],
  ["setup_sandbox"],
  ["check_network"],
  ["check_filesystem"],
  ["update_network", "check_delegated_travel"],
  ["grant_profile", "check_delegated_profile_write"],
];

const introductionTopics = [
  { id: "pizza", icon: "pizza" },
  { id: "openshell", icon: "terminal" },
  { id: "guardrails", icon: "shield" },
] as const;

export function WorkshopWizard() {
  const [language, setLanguage] = useState<Language>(defaultLanguage);
  const { workshop: copy, architecture } = locales[language];
  const errorLabels: Record<string, string> = copy.errors;
  const [run, setRun] = useState<RunView | null>(null);
  const [username, setUsername] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [started, setStarted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [connectionLost, setConnectionLost] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const poll = !run || !!run.running_action || run.resetting;
  const loginRequired = run?.error?.code === "openshift_login_required";

  useEffect(() => {
    document.documentElement.lang = language;
    document.title = `${copy.title} · ${copy.brand}`;
  }, [language, copy.title, copy.brand]);

  useEffect(() => {
    if (loginRequired) return;
    const controller = new AbortController();

    async function readIdentity() {
      const identity = await getIdentity(controller.signal).catch(() => null);
      if (!controller.signal.aborted) setUsername(identity?.username ?? null);
    }

    void readIdentity();
    return () => controller.abort();
  }, [loginRequired, refresh]);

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
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) {
          window.location.assign(new URL("/api/v1/workshop/auth/login", window.location.origin));
          return;
        }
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
        setStarted(false);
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
    ? actionGroups.findIndex((actions) => actions.includes(nextAction)) + 1
    : run
      ? actionGroups.length
      : 1;
  const index = Math.min(selected ?? (run?.id ? currentStep : 0), currentStep);
  const modules = [copy.introduction, ...copy.steps];
  const step = copy.steps[index - 1];
  const heading = step ?? copy.introduction;
  const passed = [
    started || !!run?.id,
    ...actionGroups.map((actions) =>
      actions.every((action) =>
        run?.results.some((result) => result.action === action),
      ),
    ),
  ];
  const finished = passed.filter(Boolean).length;
  const statusStep = passed[0] ? currentStep : 0;
  const busy = submitting || !!run?.running_action || !!run?.resetting;
  const actions = actionGroups[index - 1] ?? [];
  const delegated =
    actions.includes("update_network") || actions.includes("grant_profile");

  function selectStep(stepIndex: number) {
    setSelected(stepIndex);
    if (stepIndex > 0) setStarted(true);
    document.getElementById("active-step")?.scrollIntoView({ block: "start" });
  }

  function submit(request: ActionRequest) {
    setSelected(index);
    void send(() => submitAction(request));
  }

  return (
    <>
      <header className="top-bar">
        <div className="shell">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              <DiagramIcon name="pizza" />
            </span>
            <span>{copy.brand}</span>
          </div>
          <div className="top-bar-actions">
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
            {username && !loginRequired && (
              <span className="workshop-username">
                <span className="sr-only">{copy.signedInAs} </span>
                <bdi>{username}</bdi>
              </span>
            )}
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
                {finished} / {modules.length}
              </span>
            </div>
            <progress
              className="progress"
              aria-label={copy.progress}
              value={finished}
              max={modules.length}
            />
            <ol>
              {modules.map((entry, stepIndex) => {
                const status = passed[stepIndex]
                  ? "passed"
                  : stepIndex === statusStep
                    ? run?.running_action
                      ? "running"
                      : run?.error
                        ? "failed"
                        : "current"
                    : "waiting";
                return (
                  <li key={stepIndex}>
                    <button
                      type="button"
                      className="step-link"
                      aria-current={index === stepIndex ? "step" : undefined}
                      disabled={stepIndex > currentStep}
                      onClick={() => selectStep(stepIndex)}
                    >
                      <span className="step-number">
                        {stepIndex + 1}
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
              <h2 id="step-title">{heading.title}</h2>
              <p>{heading.description}</p>
            </div>
            {index === 0 ? (
              <div className="demo-introduction">
                <ul className="introduction-topics" role="list">
                  {introductionTopics.map(({ id, icon }) => (
                    <li key={id} data-topic={id}>
                      <span className="introduction-topic-icon">
                        <DiagramIcon name={icon} />
                      </span>
                      <span>{copy.introduction.topics[id]}</span>
                    </li>
                  ))}
                </ul>
                <ul className="introduction-activities">
                  {copy.introduction.activities.map((activity) => (
                    <li key={activity}>{activity}</li>
                  ))}
                </ul>
                <button
                  className="button-primary"
                  type="button"
                  onClick={() => selectStep(1)}
                >
                  {copy.introduction.start} <span aria-hidden="true">→</span>
                </button>
              </div>
            ) : (
              <ArchitectureDiagram
                key={index}
                copy={architecture}
                stage={index - 1}
                run={run}
              />
            )}
            {index !== 0 && !run && (
              <p className="text-sm text-muted" role="status">
                {copy.loading}
              </p>
            )}
            {run && index === 1 && (
              <OrderStep
                key={run.resetting ? "resetting" : "ready"}
                copy={copy}
                run={run}
                submitting={submitting || connectionLost}
                submit={submit}
              />
            )}
            {run &&
              index > 1 &&
              actions.map((action) => (
                <ActionPanel
                  key={action}
                  copy={copy}
                  action={action}
                  run={run}
                  submitting={submitting || connectionLost}
                  onRun={() => submit({ action })}
                >
                  {action === "check_network" ? (
                    <NetworkTestRequests
                      copy={copy}
                      routes={architecture.routes}
                      results={run.results}
                    />
                  ) : (
                    <SandboxActionInput
                      action={action}
                      copy={copy}
                      architecture={architecture}
                      results={run.results}
                    />
                  )}
                </ActionPanel>
              ))}
            {step && passed[index] && (
              <div className="step-footer">
                <p>{step.takeaway}</p>
                {index < modules.length - 1 ? (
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
                copy={copy}
                results={run?.results.filter((result) => actions.includes(result.action)) ?? []}
              />
            )}
          </section>
        </div>
      </main>
    </>
  );
}
