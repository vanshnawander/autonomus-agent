import { Empty, LoadError, PageHeader, Spinner } from "@/components/ui";
import { useAppData } from "@/lib/appContext";
import { RequestList } from "./RequestList";

/** Inbox of approvals and agent questions over all projects. */
export function ApprovalsPage() {
  const { approvals, questions, agents, projects } = useAppData();
  const count = approvals.length + questions.length;
  return (
    <div className="page page-narrow">
      <PageHeader
        title="Approvals"
        description="Approvals and agent questions from every project. High-risk actions always wait here, in every approval mode."
      />
      {agents.error && <LoadError what="agent questions" error={agents.error} onRetry={agents.refresh} />}
      {count > 0 ? (
        <RequestList approvals={approvals} questions={questions} showProject />
      ) : projects.loading || agents.loading ? (
        <Spinner label="Checking every project…" />
      ) : (
        <div className="panel">
          <Empty title="Nothing is waiting for you">New requests appear here and in the sidebar badge.</Empty>
        </div>
      )}
    </div>
  );
}
