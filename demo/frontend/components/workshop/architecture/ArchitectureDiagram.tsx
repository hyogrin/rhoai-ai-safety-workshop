"use client";

import type { RunView } from "@/lib/api";
import type { ArchitectureCopy } from "@/lib/locales";
import {
  codeExamples,
  denialExamples,
  setupCliCommand,
  taskLifecycleCode,
} from "./codeExamples";
import { DiagramIcon } from "./DiagramIcon";
import { scenarioFor } from "./scenarios";
import type { IconName, Route } from "./scenarios";

function describeRoute(
  route: Route,
  run: RunView | null,
  labels: ArchitectureCopy["routes"],
) {
  const verified = route.observations.some(({ action, check }) =>
    run?.results.some(
      (result) =>
        result.action === action &&
        (!check ||
          result.checks?.some(
            (item) =>
              item.id === check &&
              (item.outcome === route.direction ||
                (item.outcome === "approved" && route.direction === "allowed")),
          )),
    ),
  );
  const running = route.observations.some(
    ({ action }) => run?.running_action === action,
  );
  const proof: "checking" | "verified" | "expected" | "policy" = running
    ? "checking"
    : verified
      ? "verified"
      : route.observations.length
        ? "expected"
        : "policy";
  return { ...route, ...labels[route.id], proof };
}

type DiagramRoute = ReturnType<typeof describeRoute>;

function Node({
  icon,
  title,
  detail,
  process,
}: {
  icon: IconName;
  title: string;
  detail: string;
  process?: string;
}) {
  return (
    <div className="architecture-node">
      <DiagramIcon name={icon} />
      <span>
        <strong>{title}</strong>
        <small>{detail}</small>
        {process && <small className="architecture-process">{process}</small>}
      </span>
    </div>
  );
}

function Arrow({ label }: { label: string }) {
  return (
    <div className="architecture-arrow">
      <DiagramIcon name="arrow_forward" />
      <small>{label}</small>
    </div>
  );
}

function Routes({
  routes,
  states,
}: {
  routes: DiagramRoute[];
  states: ArchitectureCopy["states"];
}) {
  return (
    <ul className="architecture-routes">
      {routes.map((route) => (
        <li
          key={route.id}
          data-route={route.id}
          data-direction={route.direction}
          data-proof={route.proof}
        >
          <span className="architecture-edge" aria-hidden="true">
            <DiagramIcon
              name={route.direction === "blocked" ? "block" : "arrow_forward"}
            />
          </span>
          <div className="architecture-destination">
            <DiagramIcon name={route.icon} />
            <span className="architecture-destination-name">
              <strong>{route.title}</strong>
              <code>{route.target}</code>
            </span>
            <span className="architecture-outcome">
              {states[route.proof]}
              {route.proof !== "checking" && ` ${states[route.direction]}`}
            </span>
          </div>
        </li>
      ))}
    </ul>
  );
}

export function ArchitectureDiagram({
  copy,
  stage,
  run,
}: {
  copy: ArchitectureCopy;
  stage: number;
  run: RunView | null;
}) {
  const scenario = scenarioFor(stage);
  const scope = copy.scopes[scenario.scope];
  const sandboxed = scenario.pattern !== "outside";
  const tasks = scenario.tasks;
  const task = tasks?.find(({ action }) => run?.running_action === action)
    ?? tasks?.findLast(({ action }) => run?.results.some((result) => result.action === action))
    ?? tasks?.[0];
  const example = (task && denialExamples[task.action]) ?? codeExamples[scenario.scope];
  const taskResult = run?.results.find(
    (result) => result.action === task?.action,
  );
  const taskWorker = taskResult?.checks?.find(
    (check) => check.id === "temporary_agent",
  );
  const deletedTask =
    taskWorker &&
    taskResult?.checks?.find(
      (check) => check.id === task?.deletedCheck && check.outcome === "deleted",
    );
  const taskState = deletedTask
    ? "deleted"
    : run?.running_action === task?.action
      ? "running"
      : "waiting";
  const setupResult = run?.results.find(
    (result) => result.action === "setup_sandbox",
  );
  const resident = setupResult?.checks?.find(
    (check) => check.id === "resident_agent",
  );
  const legacyRun = sandboxed && Boolean(setupResult && !resident);
  const observations = legacyRun ? null : run;
  const workerTitle = task
    ? copy.toolProcess
    : sandboxed
      ? copy.residentAgent
      : copy.hostAgent;
  const worker = task ? taskWorker : resident;
  const sandboxProcess = worker?.process;
  const workerSandbox = task
    ? deletedTask?.evidence
    : setupResult?.checks?.find((check) => check.id === "sandbox_ready")
        ?.evidence;
  const savedProcess = worker?.evidence
    ? [worker.evidence, workerSandbox].filter(Boolean).join(" · ")
    : undefined;
  const hostProcess = run?.host_pid
    ? `${copy.hostPid} ${run.host_pid}`
    : undefined;
  const workerProcess = sandboxed
    ? sandboxProcess
      ? `${copy.sandboxPid} ${sandboxProcess.pid} · ${sandboxProcess.sandbox} · ID ${sandboxProcess.instance_id}`
      : savedProcess
    : hostProcess;
  const workerDetail = sandboxed
    ? "Python · resident.py"
    : "Python · demo/backend/agent.py";
  const routes = scenario.routes.map((route) => describeRoute(
    task ? {
      ...route,
      observations: route.observations.filter(({ action }) => action === task.action),
    } : route,
    observations,
    copy.routes,
  ));
  const internal = routes.filter((route) => route.local);
  const external = routes.filter((route) => !route.local);

  return (
    <figure
      className="architecture"
      aria-label={copy.title}
      data-stage={stage}
      data-pattern={scenario.pattern}
    >
      <figcaption className="architecture-caption">
        <strong>{copy.title}</strong>
        <span className="architecture-context">
          {scenario.pattern !== "outside" && (
            <span className="architecture-pattern">
              {copy.patterns[scenario.pattern]}
            </span>
          )}
          <span>{scope.label}</span>
        </span>
      </figcaption>

      <p className="architecture-lead">{scope.detail}</p>
      {legacyRun && <p className="architecture-lead">{copy.legacyRun}</p>}

      <div className="architecture-control">
        <Node icon="web" title={copy.browser} detail={copy.frontend} />
        <Arrow label={copy.control} />
        <Node
          icon={task ? "pizza" : "dns"}
          title={task ? copy.hostAgent : copy.backend}
          detail={task ? copy.hostToolCall : copy.fastapi}
          process={task ? hostProcess : undefined}
        />
        {sandboxed && (
          <>
            <Arrow label={copy.gatewayControl} />
            <Node
              icon="shield"
              title={copy.gateway}
              detail={copy.gatewayDetail}
            />
          </>
        )}
      </div>
      <div className="architecture-execute" data-sandbox={sandboxed}>
        <span>
          <DiagramIcon name="arrow_downward" />
          {task
            ? copy.toolRun.replace("{tool}", `${task.name}()`)
            : sandboxed
              ? copy.sandboxRun
              : copy.directRun}
        </span>
      </div>

      <div
        className="architecture-paths"
        data-layout={
          external.length
            ? internal.length
              ? "mixed"
              : "external"
            : "internal"
        }
      >
        <div
          className="architecture-workload"
          data-sandbox={sandboxed}
          data-task-state={task ? taskState : undefined}
        >
          <span className="architecture-boundary-label">
            {task
              ? copy.temporarySandbox
              : sandboxed
                ? copy.sandbox
                : copy.host}
            {task && ` · ${copy.taskStates[taskState]}`}
          </span>
          <div className="architecture-workload-content">
            <Node
              icon="pizza"
              title={workerTitle}
              detail={workerDetail}
              process={workerProcess}
            />
            {!!internal.length && (
              <Routes routes={internal} states={copy.states} />
            )}
          </div>
        </div>
        {!!external.length && <Routes routes={external} states={copy.states} />}
      </div>

      {deletedTask && (
        <p className="architecture-task-result" role="status">
          <DiagramIcon name="check_circle" />
          {copy.taskLifecycle.finished} <code>{deletedTask.evidence}</code>
        </p>
      )}

      <section
        className="architecture-code"
        aria-labelledby="architecture-code-title"
      >
        <div className="architecture-code-heading">
          <h3 id="architecture-code-title">{copy.codeTitle}</h3>
          <span>{example.source}</span>
        </div>
        <p>{scope.codeDetail}</p>
        <pre>
          <code>{example.code}</code>
        </pre>
        {scenario.scope === "setup" && (
          <details className="architecture-code-cli">
            <summary>{copy.setupCli}</summary>
            <pre>
              <code>{setupCliCommand}</code>
            </pre>
          </details>
        )}
        {task && (
          <details className="architecture-code-cli">
            <summary>{copy.taskLifecycle.showCode}</summary>
            <pre>
              <code>{taskLifecycleCode}</code>
            </pre>
          </details>
        )}
      </section>

      {task && (
        <table className="architecture-comparison">
          <caption>{copy.comparison.title}</caption>
          <thead>
            <tr>
              <th scope="col">{copy.comparison.criterion}</th>
              <th scope="col">{copy.comparison.residentHeader}</th>
              <th scope="col">{copy.comparison.toolHeader}</th>
            </tr>
          </thead>
          <tbody>
            {copy.comparison.rows.map(({ criterion, resident, tool }) => (
              <tr key={criterion}>
                <th scope="row">{criterion}</th>
                <td>{resident}</td>
                <td>{tool}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </figure>
  );
}
