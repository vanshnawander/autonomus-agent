import { useState } from "react";
import { Icon } from "@/components/Icon";
import { ActionMessage, Chip } from "@/components/ui";
import { useAction } from "@/hooks/useAction";
import { useConfirm } from "@/hooks/useConfirm";
import { apiClient } from "@/lib/api";
import type { PromptEntry } from "@/lib/types";

export function PromptEditor({
  entry,
  onBack,
  onDirty,
  onSaved,
}: {
  entry: PromptEntry;
  onBack: () => void;
  onDirty: (dirty: boolean) => void;
  onSaved: () => void;
}) {
  const [saved, setSaved] = useState(entry.prompt);
  const [text, setText] = useState(entry.prompt);
  const [showDefault, setShowDefault] = useState(false);
  const { busy, message, run } = useAction();
  const confirm = useConfirm();
  const dirty = text !== saved;

  const store = async (prompt: string | null, success: string) => {
    let next = saved;
    const ok = await run("save", async () => {
      next = (await apiClient.putPrompt(entry.role, prompt)).prompt;
    }, success);
    if (!ok) return;
    setSaved(next);
    setText(next);
    onDirty(false);
    onSaved();
  };
  const reset = async () => {
    const ok = await confirm({
      title: `Reset “${entry.title}”?`,
      body: "Your version is replaced by the built-in prompt.",
      action: "Reset prompt",
      danger: true,
    });
    if (ok) await store(null, "Reset to the built-in prompt.");
  };

  return (
    <article className="reader" aria-label={entry.title}>
      <header className="reader-head">
        <button className="btn btn-sm btn-ghost reader-back" onClick={onBack}>
          <Icon name="back" /> All prompts
        </button>
        <div className="reader-title">
          <h2>{entry.title}</h2>
          <p>
            {text.length.toLocaleString()} characters {dirty ? <Chip tone="warn">Unsaved</Chip> : entry.customized && <Chip tone="info">Edited</Chip>}
          </p>
        </div>
        <div className="reader-actions">
          {entry.customized && (
            <>
              <button className="btn btn-sm" aria-pressed={showDefault} onClick={() => setShowDefault(!showDefault)}>
                {showDefault ? "Hide built-in" : "Compare with built-in"}
              </button>
              <button className="btn btn-sm" onClick={reset} disabled={!!busy}>
                <Icon name="retry" /> Reset
              </button>
            </>
          )}
          <button
            className="btn btn-sm"
            disabled={!dirty || !!busy}
            onClick={() => {
              setText(saved);
              onDirty(false);
            }}
          >
            Discard
          </button>
          <button className="btn btn-sm btn-primary" onClick={() => store(text, "Saved. New agents use it.")} disabled={!dirty || !text.trim() || !!busy}>
            {busy ? "Saving…" : "Save"}
          </button>
        </div>
      </header>
      <ActionMessage message={message} />
      <div className={`prompt-body ${showDefault ? "is-comparing" : ""}`}>
        <textarea
          aria-label={`Prompt for ${entry.title}`}
          spellCheck={false}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            onDirty(e.target.value !== saved);
          }}
        />
        {showDefault && (
          <pre tabIndex={0} aria-label="Built-in prompt">
            {entry.default_prompt}
          </pre>
        )}
      </div>
    </article>
  );
}
