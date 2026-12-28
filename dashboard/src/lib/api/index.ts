// REST client for the orchestrator, one module per API area.
import { assistantApi } from "./assistant";
import { libraryApi } from "./library";
import { logsApi } from "./logs";
import { reportsApi } from "./reports";
import { sessionsApi } from "./sessions";
import { systemApi } from "./system";
import { usageApi } from "./usage";

export { errorMessage, isNotFound } from "./http";
export { paperFigureUrl, paperPdfUrl } from "./library";
export { reportFileUrl } from "./reports";
export { openEventStream, openLiveTerminal } from "./streams";

export const apiClient = { ...systemApi, ...sessionsApi, ...logsApi, ...reportsApi, ...libraryApi, ...assistantApi, ...usageApi };
