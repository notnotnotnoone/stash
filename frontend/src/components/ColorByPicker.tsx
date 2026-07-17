import "@/styles/colorby.css";

/** The TF-Projector "Color by:" control, and the reason tags are drawable at
 *  all — it owns the two pieces of cross-cutting state that decide what the
 *  map's colour actually means.
 *
 *  Default is no tag selected and colorMode "box": a clean cloud of points
 *  coloured by which box they're in, nothing editorialised until the user
 *  picks a lens (see App.tsx).
 */
export interface ColorByPickerProps {
  tags: string[];
  activeTag: string | null;
  onSelectTag: (tag: string | null) => void;
  colorMode: "box" | "cluster";
  onSetColorMode: (m: "box" | "cluster") => void;
}

export function ColorByPicker({
  tags,
  activeTag,
  onSelectTag,
  colorMode,
  onSetColorMode,
}: ColorByPickerProps) {
  return (
    <div className="colorby">
      <span className="colorby-eyebrow">color by</span>

      <div className="colorby-tags" role="listbox" aria-label="Colour by tag">
        <button
          type="button"
          className={`colorby-tag${activeTag === null ? " colorby-tag--active" : ""}`}
          role="option"
          aria-selected={activeTag === null}
          onClick={() => onSelectTag(null)}
        >
          None
        </button>
        {tags.map((tag) => {
          const active = activeTag === tag;
          return (
            <button
              key={tag}
              type="button"
              className={`colorby-tag${active ? " colorby-tag--active" : ""}`}
              role="option"
              aria-selected={active}
              // Selecting the active tag again clears it — a toggle, not a
              // one-way pick.
              onClick={() => onSelectTag(active ? null : tag)}
            >
              {tag}
            </button>
          );
        })}
      </div>

      {/* Not a colour preference: this swaps the map onto emergent clusters
          computed from the vectors alone, ignoring the user's own tags — a
          window onto where the two disagree (a headlamp tagged "camping"
          sitting inside the electronics cluster), not a theme switch. The
          label says so rather than leaving it looking like a display option. */}
      <div className="colorby-mode" role="group" aria-label="Colour source">
        <button
          type="button"
          className={`colorby-mode-btn${colorMode === "box" ? " colorby-mode-btn--active" : ""}`}
          aria-pressed={colorMode === "box"}
          onClick={() => onSetColorMode("box")}
        >
          box
        </button>
        <button
          type="button"
          className={`colorby-mode-btn${colorMode === "cluster" ? " colorby-mode-btn--active" : ""}`}
          aria-pressed={colorMode === "cluster"}
          title="Colour by emergent cluster from the vectors alone — where your tags and the geometry disagree, not a colour preference"
          onClick={() => onSetColorMode("cluster")}
        >
          cluster (vs. your tags)
        </button>
      </div>
    </div>
  );
}

export default ColorByPicker;
