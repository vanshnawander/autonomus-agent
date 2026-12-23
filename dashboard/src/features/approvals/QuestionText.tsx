import { splitTerminalExcerpt } from "@/lib/format";

/** Question text, with the terminal excerpt the server appends shown separately. */
export function QuestionText({ text }: { text: string }) {
  const { text: question, excerpt } = splitTerminalExcerpt(text);
  return (
    <>
      {question && <p className="request-question">{question.replace(/^AGENT_QUESTION:\s*/, "")}</p>}
      {excerpt && (
        <figure className="request-excerpt">
          <figcaption>The terminal shows</figcaption>
          <pre>{excerpt}</pre>
        </figure>
      )}
    </>
  );
}
