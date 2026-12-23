import type { AgentRow, ApprovalItem } from "@/lib/types";
import { ApprovalCard } from "./ApprovalCard";
import { QuestionCard } from "./QuestionCard";

/** Everything waiting on a person, answerable in place. */
export function RequestList({
  approvals,
  questions,
  showProject = false,
}: {
  approvals: ApprovalItem[];
  questions: AgentRow[];
  showProject?: boolean;
}) {
  return (
    <div className="request-list">
      {approvals.map((item) => (
        <ApprovalCard key={item.id} item={item} showProject={showProject} />
      ))}
      {questions.map((agent) => (
        <QuestionCard key={`${agent.session_id}/${agent.agent_id}`} agent={agent} showProject={showProject} />
      ))}
    </div>
  );
}
