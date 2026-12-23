import { HashRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "@/app/AppShell";
import { ConfirmProvider } from "@/components/ConfirmProvider";
import { AgentPage } from "@/features/agents/AgentPage";
import { AgentsPage } from "@/features/agents/AgentsPage";
import { ApprovalsPage } from "@/features/approvals/ApprovalsPage";
import { ComputePage } from "@/features/compute/ComputePage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { LibraryPage } from "@/features/library/LibraryPage";
import { ProjectPage } from "@/features/projects/ProjectPage";
import { ProjectsPage } from "@/features/projects/ProjectsPage";
import { PromptsPage } from "@/features/prompts/PromptsPage";
import { ReportsPage } from "@/features/reports/ReportsPage";
import { SearchPage } from "@/features/search/SearchPage";
import { ServicesPage } from "@/features/services/ServicesPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { SetupPage } from "@/features/setup/SetupPage";
import { UsagePage } from "@/features/usage/UsagePage";

/** Links saved before projects were renamed used /sessions/…. */
function RedirectOldLink() {
  const { pathname, search } = useLocation();
  return <Navigate to={pathname.replace(/^\/sessions/, "/projects") + search} replace />;
}

export default function App() {
  return (
    <HashRouter>
      <ConfirmProvider>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="projects" element={<ProjectsPage />} />
            <Route path="projects/:sid" element={<ProjectPage />} />
            <Route path="projects/:sid/agents/:aid" element={<AgentPage />} />
            <Route path="approvals" element={<ApprovalsPage />} />
            <Route path="agents" element={<AgentsPage />} />
            <Route path="library" element={<LibraryPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="search" element={<SearchPage />} />
            <Route path="compute" element={<ComputePage />} />
            <Route path="usage" element={<UsagePage />} />
            <Route path="prompts" element={<PromptsPage />} />
            <Route path="services" element={<ServicesPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="setup" element={<SetupPage />} />
            <Route path="sessions/*" element={<RedirectOldLink />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </ConfirmProvider>
    </HashRouter>
  );
}
