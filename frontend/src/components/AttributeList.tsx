import { CONFIDENCE_GATE, type Attribute } from "@/types";
import "@/styles/panels.css";

/** Renders `key: value (confidence)` and — the point of the component —
 *  visibly separates the attributes that shaped the item's vector from the
 *  ones that did not.
 *
 *  An attribute at or above CONFIDENCE_GATE went into the embedding, so it
 *  moved this item's position on the map. One below the gate is still
 *  recorded, still displayed, and still sent to the model as evidence — it was
 *  simply kept out of the vector. That difference is what makes "confidence is
 *  never 1.0" a functional rule rather than a decorative one, so it has to read
 *  at a glance.
 */
interface AttributeListProps {
  attributes: Attribute[];
}

/** Two decimals, never a percentage: confidence is never 1.0 by design, and a
 *  "99%" reading invites a 100% that cannot exist. */
function formatConfidence(confidence: number): string {
  return confidence.toFixed(2);
}

export function AttributeList({ attributes }: AttributeListProps) {
  if (attributes.length === 0) {
    return <p className="attribute-empty">No attributes recorded.</p>;
  }

  return (
    <ul className="attribute-list">
      {attributes.map((attribute, index) => {
        const embedded = attribute.confidence >= CONFIDENCE_GATE;

        return (
          <li
            key={`${attribute.key}-${index}`}
            className={`attribute ${embedded ? "attribute--embedded" : "attribute--not-embedded"}`}
          >
            <span className="attribute-key">{attribute.key}</span>
            <span className="attribute-value">{attribute.value}</span>
            <span className="attribute-confidence">
              {formatConfidence(attribute.confidence)}
            </span>
            <span className="attribute-gate">
              <span aria-hidden="true">{embedded ? "●" : "○"}</span>
              {embedded ? "embedded" : "not embedded"}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
