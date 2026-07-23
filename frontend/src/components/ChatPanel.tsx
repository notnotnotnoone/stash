import { useCallback, useEffect, useRef, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp } from "lucide-react";

import { ThinkingRow } from "@/components/ThinkingRow";
import type { ChatTurn, RetryStatus } from "@/lib/chat";
import "@/styles/chat.css";

interface ChatPanelProps {
  turns: ChatTurn[];
  loading: boolean;
  value: string;
  onValueChange: (value: string) => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
}

const MIN_HEIGHT = 22;
const MAX_HEIGHT = 120;

function formatDistance(distance: number): string {
  return distance.toFixed(2);
}

function formatMs(ms: number): string {
  return `${Math.round(ms)}ms`;
}

function retryLabel(retryStatus: RetryStatus | null | undefined): string {
  return retryStatus
    ? `trying model ${retryStatus.attempt} of ${retryStatus.maxAttempts}…`
    : "thinking…";
}

function AssistantTurn({ turn }: { turn: ChatTurn }) {
  if (turn.streaming && !turn.content) {
    // No text yet — either still searching for a working model (show retry
    // progress) or a model just committed and hasn't sent its first delta.
    return <ThinkingRow label={retryLabel(turn.retryStatus)} />;
  }

  return (
    <div className={`turn-assistant${turn.failed ? " turn-assistant--failed" : ""}`}>
      {turn.geometryNearest && (
        <div className="turn-geometry">
          <span>nearest — {turn.geometryNearest.name}</span>
          <span className="g-arrow">·</span>
          <span className="g-dist">d={formatDistance(turn.geometryNearest.distance)}</span>
          <span className="g-arrow">·</span>
          <span>{turn.geometryNearest.box_id}</span>
        </div>
      )}
      <p className="turn-answer">{turn.content}</p>
      {turn.pipeline && turn.pipeline.length > 0 && (
        <div className="turn-meta">
          {turn.pipeline.map((step, index) => (
            <span key={step.stage}>
              {index > 0 && <span className="m-dot">·</span>} {step.stage} {formatMs(step.ms)}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function ChatPanel({ turns, loading, value, onValueChange, onSubmit }: ChatPanelProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const adjustHeight = useCallback(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    textarea.style.height = `${MIN_HEIGHT}px`;
    const next = Math.max(MIN_HEIGHT, Math.min(textarea.scrollHeight, MAX_HEIGHT));
    textarea.style.height = `${next}px`;
  }, []);

  useEffect(() => {
    adjustHeight();
  }, [value, adjustHeight]);

  // Autoscroll to the newest turn whenever the transcript grows or a response
  // starts/stops loading — the "thinking" row and each new reply should
  // always be the thing in view, not something the user has to scroll to.
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [turns, loading]);

  const handleKeyDown = useCallback((e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      formRef.current?.requestSubmit();
    }
  }, []);

  const ready = value.trim().length > 0 && !loading;

  return (
    <div className="chat-panel">
      <div className="chat-scroll" ref={scrollRef}>
        {turns.length === 0 && !loading && <p className="chat-empty">Ask about your stuff…</p>}
        {turns.map((turn, index) =>
          turn.role === "user" ? (
            <div className="turn-user" key={index}>
              {turn.content}
            </div>
          ) : (
            <AssistantTurn turn={turn} key={index} />
          ),
        )}
      </div>

      <form className="chat-input-bar" ref={formRef} onSubmit={onSubmit}>
        <textarea
          ref={textareaRef}
          className="chat-textarea"
          rows={1}
          placeholder="Ask about your stuff…"
          value={value}
          disabled={loading}
          onChange={(e) => onValueChange(e.target.value)}
          onKeyDown={handleKeyDown}
        />
        <button type="submit" className={`send-btn${ready ? " ready" : ""}`} disabled={!ready} aria-label="Send">
          <ArrowUp size={16} strokeWidth={2.4} />
        </button>
      </form>
    </div>
  );
}
