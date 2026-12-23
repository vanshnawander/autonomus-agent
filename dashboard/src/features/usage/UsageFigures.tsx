import { fmtTokens, tokensIn } from "@/lib/format";
import type { TokenCounts } from "@/lib/types";

/** Headline token counts. */
export function UsageFigures({ total, controller, assistant }: { total: TokenCounts; controller: TokenCounts; assistant: TokenCounts }) {
  const figures = [
    { label: "Output", value: total.output, detail: "Written by the agents" },
    { label: "New input", value: tokensIn(total), detail: "Read for the first time" },
    { label: "Cached input", value: total.cache_read, detail: "Re-read from the cache, billed at a lower rate" },
    { label: "Controller", value: controller.output + tokensIn(controller) + controller.cache_read, detail: `${controller.requests.toLocaleString()} decisions, all tokens` },
    ...(assistant.requests
      ? [{ label: "Assistant", value: assistant.output + tokensIn(assistant) + assistant.cache_read, detail: `${assistant.requests.toLocaleString()} questions you asked, all tokens` }]
      : []),
  ];
  return (
    <div className={`kpis ${assistant.requests ? "has-five" : ""}`}>
      {figures.map((f) => (
        <div key={f.label} className="kpi">
          <span className="kpi-label">{f.label}</span>
          <span className="kpi-value" title={f.value.toLocaleString()}>
            {fmtTokens(f.value)}
          </span>
          <span className="kpi-detail">{f.detail}</span>
        </div>
      ))}
    </div>
  );
}
