import type { ActionResult } from "@/lib/api";
import type { WorkshopCopy } from "@/lib/locales";

export function TaskVerificationPanel({
  copy,
  results,
}: {
  copy: WorkshopCopy;
  results: ActionResult[];
}) {
  const labels = copy.verification;
  return (
    <section className="task-verification" aria-labelledby="verification-title">
      <h3 id="verification-title">{labels.title}</h3>
      {results.length === 0 && <p>{labels.waiting}</p>}
      {results.map(({ action, verification }) => (
        <div key={action}>
          <h4>{copy.actions[action].title}</h4>
          {verification?.result_command ? (
            <>
              <p>{labels.result}</p>
              <pre><code>{verification.result_command}</code></pre>
            </>
          ) : (
            <p>{labels.unavailable}</p>
          )}
          {verification && (
            <>
              <p>{labels.cleanup}</p>
              <pre><code>{verification.cleanup_command}</code></pre>
            </>
          )}
        </div>
      ))}
    </section>
  );
}
