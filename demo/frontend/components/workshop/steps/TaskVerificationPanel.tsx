import type { ActionResult } from "@/lib/api";
import type { WorkshopCopy } from "@/lib/locales";

export function TaskVerificationPanel({
  copy,
  completed,
  verification,
}: {
  copy: WorkshopCopy["verification"];
  completed: boolean;
  verification: ActionResult["verification"];
}) {
  return (
    <section className="task-verification" aria-labelledby="verification-title">
      <h3 id="verification-title">{copy.title}</h3>
      {verification?.result_command ? (
        <>
          <p>{copy.result}</p>
          <pre>
            <code>{verification.result_command}</code>
          </pre>
        </>
      ) : (
        <p>{completed ? copy.unavailable : copy.waiting}</p>
      )}
      {verification && (
        <>
          <p>{copy.cleanup}</p>
          <pre>
            <code>{verification.cleanup_command}</code>
          </pre>
        </>
      )}
    </section>
  );
}
