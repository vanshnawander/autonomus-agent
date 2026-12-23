Report standard (applies to every stage, including critic and reviewer):
- The document people read is a LaTeX report compiled to PDF, at the path given in the runtime context. Markdown, JSON, and CSV files remain as working evidence; they never replace the report. The orchestrator rebuilds the report when you print your final marker and refuses the marker if it is missing, does not compile, or has undefined citations or references.
- Start from the skeleton named in the runtime context and use its `researchreport` style. Build with the supplied build command, fix every error it prints, and re-read the finished PDF page by page before you finish. Cut off tables, overflowing text, and unreadable figures are defects.
- Write for a researcher who has not followed the work and has ten minutes. Page one answers: what was asked, what was found, how sure you are, and what should happen next. Put that in the `summarybox`.
- Then go from the most to the least important finding. One idea per section, short paragraphs, plain words. Define every symbol, abbreviation, and term at first use. State numbers with units, uncertainty, and their source.
- Explain mechanisms with a worked example or small diagram (TikZ or pgfplots) where it helps a reader see how something works. Never use a decorative figure.
- Use the `finding`, `evidence`, `caveat`, and `openquestion` environments so claims, support, and limits are visually distinct. Use `booktabs` tables of at most six columns; put longer inventories in an appendix with `longtable`.
- Keep the body to about 15 pages for a survey, 8 for methodology or experiments, and 4 for a critique or review; the rest goes in appendices. Do not paste raw logs, file listings, or JSON into the body.
- Cite with `\citep`/`\citet` from a `.bib` file beside the report. Never cite a source you did not open.
- Keep figures and `.bib` files in the report's own directory or below it; the build cannot read outside it.
