import type { Library, LibrarySummary, PaperDetail } from "../types";
import { api, BASE, query, seg, send } from "./http";

export function paperPdfUrl(run: string, id: string): string {
  return `${BASE}/library/${seg(run)}/pdf${query({ id })}`;
}

export function paperFigureUrl(run: string, id: string, page?: number): string {
  return `${BASE}/library/${seg(run)}/figure${query(page ? { id, page: String(page) } : { id })}`;
}

export const libraryApi = {
  listLibraries: () => api<LibrarySummary[]>("/library"),
  library: (run: string) => api<Library>(`/library/${seg(run)}`),
  paper: (run: string, id: string) => api<PaperDetail>(`/library/${seg(run)}/paper${query({ id })}`),
  markRead: (run: string, paper: string, read: boolean) =>
    api<Record<string, number>>(`/library/${seg(run)}/read`, send("PUT", { paper, read })),
};
