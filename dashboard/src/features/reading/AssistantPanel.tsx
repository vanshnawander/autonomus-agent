import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { LoadError } from "@/components/ui";
import { MarkdownView } from "@/features/reports/MarkdownView";
import { useAsync } from "@/hooks/useAsync";
import { apiClient, errorMessage } from "@/lib/api";
import type { AssistantMessage } from "@/lib/types";
import type { RenderText } from "./linkText";

const SUGGESTIONS: Record<string, string[]> = {
  paper: ["Explain this paper simply", "What is the main result, and how strong is the evidence?", "What should I be sceptical about?"],
  idea: ["Explain this idea simply", "How does it differ from the closest prior work?", "What could make this experiment fail?"],
  file: ["Summarise this document", "What are the most important points to check?", "Explain the hardest part simply"],
};

/** Conversation about the open document. Give it `key={item}`: each document has its own thread. */
export function AssistantPanel({
  run,
  item,
  idea,
  selection,
  onClearSelection,
  renderText,
  onClose,
}: {
  run: string;
  item: string;
  idea?: number;
  /** Text selected in the document. */
  selection: string | null;
  onClearSelection: () => void;
  renderText: RenderText;
  onClose: () => void;
}) {
  const thread = useAsync(() => apiClient.assistantThread(run, item), `assistant:${run}/${item}`);
  const [added, setAdded] = useState<AssistantMessage[]>([]);
  const [cleared, setCleared] = useState(false);
  const [draft, setDraft] = useState("");
  const [answer, setAnswer] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const request = useRef<AbortController | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const messages = [...(cleared ? [] : (thread.data?.messages ?? [])), ...added];
  const busy = answer !== null;

  useEffect(() => {
    input.current?.focus({ preventScroll: true });
    return () => request.current?.abort();
  }, []);

  useEffect(() => {
    log.current?.scrollTo(0, log.current.scrollHeight);
  }, [messages.length, answer]);

  const ask = useCallback(
    async (text: string) => {
      const question = text.trim();
      if (!question || request.current) return;
      const controller = new AbortController();
      request.current = controller;
      const now = () => Date.now() / 1000;
      const asked: AssistantMessage = { role: "user", text: question, at: now(), selection, partial: false };
      setAdded((list) => [...list, asked]);
      setDraft("");
      setError(null);
      setNote(null);
      setAnswer("");
      let written = "";
      let failed: string | null = null;
      let complete = false;
      try {
        await apiClient.askAssistant(
          run,
          { item, question, idea, selection: selection ?? undefined },
          (event) => {
            if ("delta" in event) {
              written += event.delta;
              setAnswer(written);
            } else if ("error" in event) failed = event.error;
            else if ("truncated" in event) setNote("This document is very long, so the assistant only sees the first part.");
            else complete = true;
          },
          controller.signal,
        );
      } catch (e) {
        if (!controller.signal.aborted) failed = errorMessage(e);
      }
      if (!complete && !failed && !controller.signal.aborted) failed = "The answer stopped early. Ask again.";
      request.current = null;
      if (written) setAdded((list) => [...list, { role: "assistant", text: written, at: now(), selection: null, partial: !complete }]);
      else {
        // Failed or stopped before the first word: hand the question back.
        setAdded((list) => list.filter((m) => m !== asked));
        setDraft(question);
      }
      setError(failed);
      setAnswer(null);
      onClearSelection();
    },
    [run, item, idea, selection, onClearSelection],
  );

  const clear = async () => {
    try {
      await apiClient.clearAssistantThread(run, item);
      setAdded([]);
      setCleared(true);
    } catch (e) {
      setError(errorMessage(e));
    }
    setConfirming(false);
  };

  return (
    <aside className="assistant" aria-label="Assistant">
      <header>
        <div>
          <h3>Assistant</h3>
          <p>Answers from the open document{thread.data ? ` · ${thread.data.model}` : ""}</p>
        </div>
        {messages.length > 0 && !busy && (
          <button className="btn btn-sm btn-ghost" onClick={() => (confirming ? void clear() : setConfirming(true))} onBlur={() => setConfirming(false)}>
            {confirming ? "Delete this chat?" : "Clear"}
          </button>
        )}
        <button className="btn btn-sm btn-ghost btn-icon" onClick={onClose} aria-label="Close assistant">
          <Icon name="cross" />
        </button>
      </header>
      <div className="assistant-log" ref={log} tabIndex={0} role="log" aria-label="Conversation">
        {thread.error && <LoadError what="the conversation" error={thread.error} onRetry={thread.refresh} />}
        {!messages.length && !busy && !thread.error && (
          <div className="assistant-start">
            <p>Ask anything about what you're reading. Select text in a summary first to ask about that passage.</p>
            {(SUGGESTIONS[item.split(":")[0]] ?? SUGGESTIONS.file).map((s) => (
              <button key={s} className="btn btn-sm" onClick={() => void ask(s)}>
                {s}
              </button>
            ))}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`assistant-message is-${m.role}`}>
            {m.selection && <blockquote>{m.selection}</blockquote>}
            {m.role === "user" ? <p>{m.text}</p> : <MarkdownView text={m.text} renderText={renderText} />}
            {m.partial && <p className="muted">Stopped before the end.</p>}
          </div>
        ))}
        {busy && (
          <div className="assistant-message is-assistant" aria-busy="true">
            {answer ? <MarkdownView text={answer} renderText={renderText} /> : <p className="muted">Reading the document…</p>}
          </div>
        )}
      </div>
      {note && <p className="assistant-note">{note}</p>}
      {error && (
        <p className="assistant-note inline-error" role="alert">
          {error}
        </p>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void ask(draft);
        }}
      >
        {selection && (
          <div className="assistant-selection">
            <span>About: “{selection.length > 140 ? `${selection.slice(0, 140)}…` : selection}”</span>
            <button type="button" className="btn btn-sm btn-ghost btn-icon" onClick={onClearSelection} aria-label="Don't use the selected text">
              <Icon name="cross" />
            </button>
          </div>
        )}
        <textarea
          ref={input}
          rows={3}
          maxLength={4000}
          value={draft}
          aria-label="Your question"
          placeholder="Ask a question"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void ask(draft);
            }
          }}
        />
        <div className="assistant-send">
          <span className="muted">Enter sends, Shift+Enter adds a line</span>
          {busy ? (
            // Keys keep these apart: reusing the element would turn the click on Stop into a submit.
            <button key="stop" type="button" className="btn btn-sm" onClick={() => request.current?.abort()}>
              <Icon name="stop" /> Stop
            </button>
          ) : (
            <button key="ask" className="btn btn-sm btn-primary" disabled={!draft.trim()}>
              <Icon name="send" /> Ask
            </button>
          )}
        </div>
      </form>
    </aside>
  );
}
