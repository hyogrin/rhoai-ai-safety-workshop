"use client";

import type { ReactNode } from "react";
import { DiagramIcon } from "@/components/workshop/architecture/DiagramIcon";
import type { Action, ActionResult, Check, RunView } from "@/lib/api";
import type { WorkshopCopy } from "@/lib/locales";

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

function ResultChecks({
  checks,
  copy,
}: {
  checks: Check[];
  copy: WorkshopCopy;
}) {
  const checkLabels: Record<string, string> = copy.checks;
  const outcomes = checks.filter((check) => check.id !== "temporary_agent");
  return (
    <div className="mt-4">
      <ul className="result-list">
        {outcomes.map((check) => (
          <li className="result-row" key={check.id}>
            <div>
              <p className="font-medium">{checkLabels[check.id] ?? check.id}</p>
              {check.outside_receipt && (
                <p className="mt-1 text-xs text-muted">
                  {copy.evidence.outsideReceipt}{" "}
                  <code>{check.outside_receipt}</code>
                </p>
              )}
              {check.receipt && (
                <p className="mt-1 text-xs text-muted">
                  {check.layer === "network"
                    ? copy.evidence.sandboxReceipt
                    : copy.evidence.receipt}{" "}
                  <code>{check.receipt}</code>
                </p>
              )}
              {check.total_cents != null && (
                <p className="mt-1 text-xs text-muted">
                  {copy.evidence.chargeAmount}{" "}
                  {dollars.format(check.total_cents / 100)}
                </p>
              )}
              {check.id === "travel_connection" && check.evidence && (
                <p className="mt-1 text-xs text-muted">
                  <code>{check.evidence}</code>
                </p>
              )}
            </div>
            <span className={`pill pill-${check.outcome}`}>
              {copy.outcome[check.outcome]}
            </span>
          </li>
        ))}
      </ul>
      <details className="evidence">
        <summary>{copy.evidence.title}</summary>
        <dl>
          {outcomes.map((check) => (
            <div key={check.id}>
              <dt>{checkLabels[check.id] ?? check.id}</dt>
              <dd>
                {check.layer && <span>{copy.evidence[check.layer]}</span>}
                {check.id !== "travel_connection" &&
                  check.evidence &&
                  check.evidence !== "charged=false" && (
                    <code>{check.evidence}</code>
                  )}
                {check.demo_card_ref && (
                  <span>
                    {copy.evidence.demoCard} <code>{check.demo_card_ref}</code>
                  </span>
                )}
              </dd>
            </div>
          ))}
        </dl>
      </details>
    </div>
  );
}

function pizzaQuantity(
  count: number,
  quantities: WorkshopCopy["cart"]["quantity"],
) {
  const template = count === 1 ? quantities.one : quantities.other;
  return template.replace("{count}", String(count));
}

function CartCard({
  cart,
  copy,
}: {
  cart: NonNullable<ActionResult["carts"]>[number];
  copy: WorkshopCopy;
}) {
  const itemLabels: Record<string, string> = copy.items;
  const quantities = new Map<string, number>();
  for (const item of cart.items) {
    quantities.set(item, (quantities.get(item) ?? 0) + 1);
  }

  return (
    <div className="cart">
      <header className="cart-summary">
        <div>
          <h4>{copy.cart.title}</h4>
          <p>
            {copy.cart.total}{" "}
            {pizzaQuantity(cart.items.length, copy.cart.quantity)}
            {" · "}
            {copy.cart.vegetarian}{" "}
            {pizzaQuantity(cart.vegetarian_pizzas, copy.cart.quantity)}
          </p>
        </div>
        <strong>{dollars.format(cart.total_cents / 100)}</strong>
      </header>
      <ul className="cart-items">
        {Array.from(quantities, ([item, quantity]) => (
          <li className="cart-item" key={item}>
            <span className="cart-item-icon">
              <DiagramIcon name="pizza" />
            </span>
            <span className="cart-item-name">{itemLabels[item] ?? item}</span>
            <strong className="cart-item-quantity">
              {pizzaQuantity(quantity, copy.cart.quantity)}
            </strong>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ResultCarts({
  carts,
  copy,
}: {
  carts: ActionResult["carts"];
  copy: WorkshopCopy;
}) {
  return (
    <div className="cart-grid">
      {carts?.map((cart, index) => (
        <CartCard cart={cart} copy={copy} key={index} />
      ))}
    </div>
  );
}

export function ActionPanel({
  copy,
  action,
  run,
  submitting,
  onRun,
  inputReady = true,
  children,
}: {
  copy: WorkshopCopy;
  action: Action;
  run: RunView;
  submitting: boolean;
  onRun: () => void;
  inputReady?: boolean;
  children?: ReactNode;
}) {
  const content = copy.actions[action];
  const result = run.results.find((entry) => entry.action === action);
  const running = run.running_action === action;
  const current = run.next_action === action;
  const headingId = `action-title-${action}`;
  const call = result?.tool_call;
  const canRun =
    current &&
    inputReady &&
    !submitting &&
    !run.running_action &&
    !run.resetting &&
    run.environment_ready &&
    run.error?.retryable !== false;

  return (
    <article
      className="action-card"
      aria-labelledby={headingId}
      aria-busy={running}
    >
      <div className="action-heading">
        <div>
          <h3 id={headingId}>{content.title}</h3>
          <p>{content.description}</p>
        </div>
        {result && (
          <span className="pill pill-passed">{copy.status.passed}</span>
        )}
        {!result && !current && (
          <span className="pill pill-waiting">{copy.status.waiting}</span>
        )}
      </div>
      {children}
      {current && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            className="button-primary"
            type="button"
            disabled={!canRun}
            onClick={onRun}
          >
            {running
              ? copy.status.running
              : run.error?.retryable
                ? copy.tryAgain
                : content.button}
          </button>
          {running && (
            <p
              role="status"
              className="flex items-center gap-2 text-sm text-muted"
            >
              <span aria-hidden="true" className="spinner" />
              {content.running}
            </p>
          )}
        </div>
      )}
      {call && (
        <div className="tool-call">
          <span>{copy.command.toolCall}</span>
          <code>
            {call.name}(
            {Object.keys(call.arguments).length
              ? JSON.stringify(call.arguments)
              : ""}
            )
          </code>
        </div>
      )}
      {result?.carts?.length ? (
        <ResultCarts carts={result.carts} copy={copy} />
      ) : null}
      {result?.checks?.length ? (
        <ResultChecks checks={result.checks} copy={copy} />
      ) : null}
    </article>
  );
}
