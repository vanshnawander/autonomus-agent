import type {
  AgentClisResponse,
  HealthResponse,
  PreflightResponse,
  PromptEntry,
  SearchResponse,
  ServerEntry,
  ServiceAction,
  ServiceEntry,
  SettingsResponse,
  SettingValue,
  SystemInfo,
} from "../types";
import { api, query, seg, send } from "./http";

export const systemApi = {
  health: () => api<HealthResponse>("/health"),
  preflight: () => api<PreflightResponse>("/preflight"),
  agentClis: () => api<AgentClisResponse>("/agent-clis"),
  systemInfo: () => api<SystemInfo>("/system"),
  listServers: () => api<ServerEntry[]>("/servers"),

  getSettings: () => api<SettingsResponse>("/settings"),
  /** null resets a key to its environment or built-in default. */
  putSettings: (values: Record<string, SettingValue | null>) =>
    api<SettingsResponse>("/settings", send("PUT", { values })),

  listPrompts: () => api<PromptEntry[]>("/prompts"),
  /** null resets the prompt to the built-in text. */
  putPrompt: (role: string, prompt: string | null) => api<PromptEntry>(`/prompts/${seg(role)}`, send("PUT", { prompt })),

  listServices: () => api<ServiceEntry[]>("/services"),
  runServiceAction: (id: string, action: ServiceAction) =>
    api<{ ok: boolean; detail: string }>(`/services/${seg(id)}/${action}`, send("POST")),

  search: (q: string, limit = 30) => api<SearchResponse>(`/search${query({ q, limit })}`),
};
