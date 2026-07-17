import type { Item, ProjectionMeta } from "@/types";
import { AttributeList } from "@/components/AttributeList";
import "@/styles/panels.css";

/** One item's full record, the exact prompt the model received, and what the
 *  projection actually is. Collapsed by default — it is reference material, not
 *  something you read on every query. `open` is owned by the parent.
 */
interface InspectorProps {
  item: Item | null;
  promptSent: string | null;
  projection: ProjectionMeta | null;
  /** Full exception detail from the last failed reasoning call, e.g.
   *  "RouterBusy: All retries exhausted for tier 'default'". Null when the
   *  last call succeeded or no search has run yet. */
  error: string | null;
  open: boolean;
  onToggle: () => void;
}

function formatConfidence(confidence: number): string {
  return confidence.toFixed(2);
}

function formatPercent(ratio: number): string {
  return `${(ratio * 100).toFixed(1)}%`;
}

function SelectedItem({ item }: { item: Item | null }) {
  if (!item) {
    return <p className="inspector-empty">Click a point to inspect it</p>;
  }

  return (
    <div>
      <h3 className="inspector-item-name">{item.name}</h3>
      <p className="inspector-item-where">
        {item.box_id} · {item.location}
      </p>

      {item.tags.length > 0 && (
        // Tags carry confidences but no gate marker: tags are never embedded at
        // any confidence, so the gated-in/gated-out language is reserved for
        // attributes, where it means something.
        <ul className="inspector-tags">
          {item.tags.map((tag, index) => (
            <li className="inspector-tag" key={`${tag.tag}-${index}`}>
              {tag.tag}
              <span className="inspector-tag-confidence">
                {formatConfidence(tag.confidence)}
              </span>
            </li>
          ))}
        </ul>
      )}

      <AttributeList attributes={item.attributes} />
    </div>
  );
}

function Projection({ projection }: { projection: ProjectionMeta | null }) {
  if (!projection) {
    return <p className="inspector-empty">No projection yet.</p>;
  }

  const { method, n_items, explained_variance } = projection;
  const totalVariance = explained_variance
    ? explained_variance.reduce((sum, axis) => sum + axis, 0)
    : null;

  return (
    <dl className="inspector-projection">
      <dt>method</dt>
      <dd>{method}</dd>

      <dt>items</dt>
      <dd>{n_items}</dd>

      <dt>variance explained</dt>
      <dd>
        {/* Stated plainly. Any projection of 1536 dimensions into 3 is a heavy
            shadow, and the app being honest about how lossy its own picture is
            is a feature — so this is rendered as fact, not as a caveat and not
            in a warning colour. */}
        {totalVariance !== null && explained_variance ? (
          <>
            {formatPercent(totalVariance)}{" "}
            <span className="inspector-variance-axes">
              ({explained_variance.map(formatPercent).join(" · ")})
            </span>
          </>
        ) : (
          <span className="inspector-variance-none">
            not reported {method === "umap" ? "— umap has no such measure" : "— fewer than 3 components fitted"}
          </span>
        )}
      </dd>
    </dl>
  );
}

export function Inspector({
  item,
  promptSent,
  projection,
  error,
  open,
  onToggle,
}: InspectorProps) {
  return (
    <section className="inspector">
      <button
        type="button"
        className="inspector-toggle panel-toggle"
        aria-expanded={open}
        aria-controls="inspector-body"
        onClick={onToggle}
      >
        <span className="inspector-caret" aria-hidden="true">
          {open ? "▾" : "▸"}
        </span>
        inspector
        {item && <span className="inspector-subject">{item.name}</span>}
      </button>

      {open && (
        <div className="inspector-body" id="inspector-body">
          {error && (
            <div>
              <h2 className="inspector-section-title inspector-section-title-error">
                reasoning error
              </h2>
              {/* Verbatim exception detail from the failed router.generate call —
                  which providers were tried and why they all failed, not just a
                  generic "unreachable" message. */}
              <pre className="inspector-error panel-focusable" tabIndex={0}>
                {error}
              </pre>
            </div>
          )}

          <div>
            <h2 className="inspector-section-title">selected item</h2>
            <SelectedItem item={item} />
          </div>

          <div>
            <h2 className="inspector-section-title">prompt sent</h2>
            {promptSent === null ? (
              <p className="inspector-empty">Nothing sent yet.</p>
            ) : (
              // Verbatim. Not truncated, not prettified, not re-wrapped —
              // seeing exactly what the model received is the point. It scrolls
              // inside its own box so the page body never scrolls sideways.
              <pre className="inspector-prompt panel-focusable" tabIndex={0}>
                {promptSent}
              </pre>
            )}
          </div>

          <div>
            <h2 className="inspector-section-title">projection</h2>
            <Projection projection={projection} />
          </div>
        </div>
      )}
    </section>
  );
}
