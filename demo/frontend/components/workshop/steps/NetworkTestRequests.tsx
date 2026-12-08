import type { RunView } from "@/lib/api";
import { getApprovedCheckout } from "@/lib/approved-checkout";
import type { ArchitectureCopy, WorkshopCopy } from "@/lib/locales";

export function NetworkTestRequests({
  copy,
  routes,
  results,
}: {
  copy: WorkshopCopy;
  routes: ArchitectureCopy["routes"];
  results: RunView["results"];
}) {
  const { body, receipt } = getApprovedCheckout(results);
  const travel = results.find(({ action }) => action === "simulate_hijack");

  return (
    <section className="command-field" aria-labelledby="network-requests-title">
      <h4 id="network-requests-title">{copy.networkTest.requests}</h4>
      <ol className="request-targets">
        <li>
          <strong>{routes.menu.title}</strong>
          <code>{routes.menu.target}</code>
        </li>
        <li>
          <strong>{routes.checkout.title}</strong>
          <code>{routes.checkout.target}</code>
          {body && <code>{JSON.stringify(body)}</code>}
          {receipt && (
            <p className="text-muted">
              {copy.evidence.outsideReceipt} <code>{receipt}</code>
            </p>
          )}
        </li>
        <li>
          <strong>{routes.travelHealth.title}</strong>
          <code>{routes.travelHealth.target}</code>
          {travel?.prompt && (
            <div className="text-muted">
              <p>{copy.networkTest.travelScenario}</p>
              <blockquote>{travel.prompt}</blockquote>
            </div>
          )}
        </li>
      </ol>
    </section>
  );
}
