/** Shimmer + spinner row used wherever the app needs to say "something is
 *  happening, no content yet" — an in-flight chat turn (ChatPanel.tsx) and
 *  a cold-start projection fit (Projector.tsx) both reuse this rather than
 *  each inventing their own loading animation. Styles live in chat.css
 *  (.thinking/.shimmer/.loader-path); importing that file is a no-op if the
 *  caller already has. */
import "@/styles/chat.css";

export function ThinkingRow({ label }: { label: string }) {
  return (
    <div className="thinking" aria-live="polite">
      <svg
        width="16"
        height="16"
        viewBox="0 0 19 19"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <path
          className="loader-path"
          d="M4.43431 2.42415C-0.789139 6.90104 1.21472 15.2022 8.434 15.9242C15.5762 16.6384 18.8649 9.23035 15.9332 4.5183C14.1316 1.62255 8.43695 0.0528911 7.51841 3.33733C6.48107 7.04659 15.2699 15.0195 17.4343 16.9241"
          stroke="currentColor"
          strokeWidth={2}
          strokeLinecap="round"
        />
      </svg>
      <span className="shimmer">{label}</span>
    </div>
  );
}

export default ThinkingRow;
