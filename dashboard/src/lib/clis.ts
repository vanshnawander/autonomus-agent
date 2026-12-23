import { FALLBACK_CLIS } from "./format";
import type { AgentCliInfo, AgentClisResponse, PreflightResponse } from "./types";

export interface ResolvedClis {
  defaultCli: string;
  clis: AgentCliInfo[];
}

const defaultFirst = (clis: AgentCliInfo[], name: string) => [...clis].sort((a, b) => Number(b.name === name) - Number(a.name === name));

/** Agent CLIs from /agent-clis, or reconstructed from preflight until it answers. */
export function resolveClis(data: AgentClisResponse | null, preflight: PreflightResponse | null): ResolvedClis {
  if (data?.clis?.length) return { defaultCli: data.default, clis: defaultFirst(data.clis, data.default) };
  const checks = preflight?.checks ?? {};
  return {
    defaultCli: "claude-code",
    clis: FALLBACK_CLIS.map((cli) => ({ ...cli, installed: checks[`cli:${cli.name}`]?.ok ?? false })),
  };
}
