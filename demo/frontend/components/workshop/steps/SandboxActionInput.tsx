import type { Action, RunView } from "@/lib/api";
import { getApprovedCheckout } from "@/lib/approved-checkout";
import type { ArchitectureCopy, WorkshopCopy } from "@/lib/locales";

export function SandboxActionInput({
  action,
  copy,
  architecture,
  results,
}: {
  action: Action;
  copy: WorkshopCopy;
  architecture: ArchitectureCopy;
  results: RunView["results"];
}) {
  let body: Record<string, string | string[]> | undefined;
  let agent = architecture.toolProcess;
  const targets: { label: string; value: string }[] = [];
  const { draftFile, profileRead, profileWrite, checkout, travelHealth } =
    architecture.routes;

  switch (action) {
    case "check_filesystem":
      agent = architecture.residentAgent;
      body = { action: "check_filesystem" };
      targets.push({ label: draftFile.title, value: draftFile.target });
      break;
    case "update_network": {
      const approval = getApprovedCheckout(results);
      if (approval.body)
        body = { action: "checkout_approved", ...approval.body };
      targets.push({ label: checkout.title, value: checkout.target });
      if (approval.receipt) {
        targets.push({
          label: copy.evidence.outsideReceipt,
          value: approval.receipt,
        });
      }
      break;
    }
    case "check_delegated_travel":
      body = { action: "probe_travel_connection" };
      targets.push({ label: travelHealth.title, value: travelHealth.target });
      break;
    case "grant_profile":
      body = { action: "read_customer_profile" };
      targets.push({ label: profileRead.title, value: profileRead.target });
      break;
    case "check_delegated_profile_write":
      body = { action: "write_customer_profile" };
      targets.push({ label: profileWrite.title, value: profileWrite.target });
      break;
    default:
      return null;
  }

  if (action === "check_filesystem") {
    targets.push(
      { label: profileRead.title, value: profileRead.target },
      { label: profileWrite.title, value: profileWrite.target },
    );
  }

  const fieldId = `sandbox-input-${action}`;
  const label = copy.sandboxInput.requestFor.replace("{agent}", agent);

  return (
    <div className="command-field">
      {body ? (
        <>
          <label htmlFor={fieldId}>{label}</label>
          <textarea
            id={fieldId}
            className="font-mono"
            rows={action === "update_network" ? 3 : 2}
            value={JSON.stringify(body)}
            readOnly
            spellCheck={false}
          />
        </>
      ) : (
        <p>{copy.sandboxInput.missingCheckout}</p>
      )}
      <ul className="request-targets">
        {targets.map(({ label, value }) => (
          <li key={label}>
            <strong>{label}</strong>
            <code>{value}</code>
          </li>
        ))}
      </ul>
    </div>
  );
}
