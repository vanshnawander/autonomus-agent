import type { ArtifactFile, HypothesisPage, ReportEntry } from "../types";
import { api, ApiError, BASE, query, seg, send } from "./http";

/** URL of one workspace file. `version` only defeats the browser cache after a rebuild. */
export function reportFileUrl(run: string, path: string, version?: number): string {
  return `${BASE}/reports/${seg(run)}/file${query({ path, v: version })}`;
}

export interface TextFile {
  text: string;
  /** True when only the first `maxBytes` were read. */
  truncated: boolean;
}

export const reportsApi = {
  listReports: () => api<ReportEntry[]>("/reports"),
  listSessionReports: (sid: string) => api<ReportEntry[]>(`/sessions/${seg(sid)}/reports`),
  listHypotheses: (sid: string) => api<HypothesisPage[]>(`/sessions/${seg(sid)}/hypotheses`),
  compileReport: (run: string, path: string) =>
    api<ReportEntry>(`/reports/${seg(run)}/compile`, send("POST", { path })),
  listFiles: (run: string) => api<ArtifactFile[]>(`/reports/${seg(run)}/files`),

  /** Read at most `maxBytes` of a text file; artifacts such as search logs can be very large. */
  readText: async (run: string, path: string, maxBytes = 400_000): Promise<TextFile> => {
    const res = await fetch(reportFileUrl(run, path));
    if (!res.ok || !res.body) throw new ApiError(res.status, `Couldn't read ${path} (${res.status}).`);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let text = "";
    let read = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return { text: text + decoder.decode(), truncated: false };
      read += value.byteLength;
      text += decoder.decode(value, { stream: true });
      if (read >= maxBytes) {
        await reader.cancel();
        return { text, truncated: true };
      }
    }
  },
};
