import type { GeometryNearest } from "@/types";
import "@/styles/panels.css";

/** Two voices, side by side: what the geometry pointed at, and what the model
 *  actually answered.
 *
 *  The vector search is often confidently, specifically wrong. Asked "do I have
 *  a screwdriver?", the nearest item by distance is `box of assorted screws` at
 *  0.96 — a real box, a real number — and the right answer is still "no". This
 *  panel is where that gets watched.
 *
 *  The divergence is a FEATURE, not an error state: it is the justification for
 *  the LLM existing, made visible. So nothing here is styled as a warning. The
 *  whole argument is carried by one contrast — `--geometry` muted because it
 *  has an opinion, `--reasoning` bright and larger because it decides.
 */
interface DivergencePanelProps {
  geometryNearest: GeometryNearest | null;
  answer: string;
  loading: boolean;
}

function formatDistance(distance: number): string {
  return distance.toFixed(2);
}

export function DivergencePanel({
  geometryNearest,
  answer,
  loading,
}: DivergencePanelProps) {
  return (
    <section className="divergence" aria-label="Geometry versus reasoning">
      {/* Absent when the inventory is empty or nothing survived the prefilter.
          There is no geometry opinion to show, so no row is drawn — rather than
          an empty one implying the geometry had nothing to say about a question
          it was never asked. */}
      {geometryNearest && (
        <div className="divergence-row divergence-geometry">
          <span className="panel-eyebrow">nearest by geometry</span>
          <span className="divergence-arrow" aria-hidden="true">
            →
          </span>
          <span className="divergence-body">
            <span className="divergence-name">{geometryNearest.name}</span>
            <span className="divergence-distance">
              {formatDistance(geometryNearest.distance)}
            </span>
            <span className="divergence-box">{geometryNearest.box_id}</span>
          </span>
        </div>
      )}

      <div className="divergence-row divergence-reasoning">
        <span className="panel-eyebrow">answer by reasoning</span>
        <span className="divergence-arrow" aria-hidden="true">
          →
        </span>
        {loading ? (
          <p className="divergence-answer divergence-answer--pending" aria-busy="true">
            reasoning…
          </p>
        ) : (
          <p className="divergence-answer">{answer}</p>
        )}
      </div>
    </section>
  );
}
