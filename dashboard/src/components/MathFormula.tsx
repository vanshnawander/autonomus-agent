import { renderToString } from "katex";
import "katex/dist/katex.min.css";

/** One LaTeX formula. KaTeX escapes its input and `trust: false` blocks links and HTML commands. */
export default function MathFormula({ tex, block }: { tex: string; block: boolean }) {
  const html = renderToString(tex, { displayMode: block, throwOnError: false, trust: false, strict: "ignore" });
  return <span className={block ? "math-block" : undefined} dangerouslySetInnerHTML={{ __html: html }} />;
}
