import type { PipelineStep } from "@/types";
import "@/styles/panels.css";

/** The ambient, always-visible record of what the last request actually cost.
 *
 *  Every millisecond here is measured on the server with `time.perf_counter()`,
 *  never estimated — so it is rendered exactly as measured, including when it
 *  is ugly. The `project` stage matters most for that: a strip reporting
 *  `embed 180ms -> fill 3ms -> reason 420ms` while the request really took four
 *  seconds (a UMAP refit) is worse than no strip at all.
 */
interface PipelineStripProps {
  steps: PipelineStep[];
  loading: boolean;
}

/** Stage names shown as pending placeholders while a request is in flight, so
 *  the strip has a shape to fill rather than popping into existence.
 *
 *  This list is display-only and deliberately not typed as `PipelineStage`:
 *  the strip renders whatever stages the server actually sends, in server
 *  order, and a stage missing from this list still renders when it arrives.
 *  See the report — `PipelineStage` in types.ts does not yet include
 *  "project", though the backend is adding it.
 */
const PENDING_STAGES: readonly string[] = ["embed", "fill", "project", "reason"];

/** Raw milliseconds, always. Never rescaled to "4.1s" — the point of the strip
 *  is that a four-second refit looks like four thousand of something. */
function formatMs(ms: number): string {
  return `${Math.round(ms)}ms`;
}

function StepFigures({ step }: { step: PipelineStep }) {
  return (
    <>
      <span className="pipeline-stage">{step.stage}</span>
      <span className="pipeline-dot" aria-hidden="true">
        ·
      </span>
      <span className="pipeline-ms">{formatMs(step.ms)}</span>
      <span className="pipeline-dot" aria-hidden="true">
        ·
      </span>
      <span className="pipeline-detail">{step.detail}</span>
    </>
  );
}

export function PipelineStrip({ steps, loading }: PipelineStripProps) {
  const arrived = new Set<string>(steps.map((step) => step.stage));

  // Measured stages first, in the order the server reported them. While a
  // request is in flight, any stage still outstanding trails behind as a
  // pending placeholder and lights up when its measurement arrives. Idle with
  // nothing measured yet, the placeholders give the bar its resting shape.
  //
  // Once a request has completed we show only what was actually measured — a
  // stage left sitting in "pending" after the fact would be a claim about work
  // that never got timed.
  const showPlaceholders = loading || steps.length === 0;
  const pending = showPlaceholders
    ? PENDING_STAGES.filter((stage) => !arrived.has(stage))
    : [];

  return (
    <div className="pipeline" aria-label="Request pipeline" aria-busy={loading}>
      <ol className="pipeline-track">
        {steps.map((step, index) => (
          <li className="pipeline-step" key={`${step.stage}-${index}`}>
            <StepFigures step={step} />
            {(index < steps.length - 1 || pending.length > 0) && (
              <span className="pipeline-arrow" aria-hidden="true">
                →
              </span>
            )}
          </li>
        ))}

        {pending.map((stage, index) => (
          <li
            className={`pipeline-step pipeline-step--pending${loading ? " pipeline-step--waiting" : ""}`}
            key={`pending-${stage}`}
          >
            <span className="pipeline-stage">{stage}</span>
            {index < pending.length - 1 && (
              <span className="pipeline-arrow" aria-hidden="true">
                →
              </span>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}
