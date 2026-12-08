import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Badge, Card, EmptyState, PageHeader, Skeleton } from "@/components/ui";
import { RiskBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import type { Agreement, Blocker } from "@/types";

export default function Approvals() {
  const nav = useNavigate();
  const pending = useQuery({ queryKey: ["approvals-pending"], queryFn: () => api.get<(Agreement & { blockers: Blocker[] })[]>("/approvals/pending") });
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Waiting for approval"
        description="Contracts that have finished review and need a final decision. “Ready” means nothing is blocking approval; otherwise open the contract to see what still needs attention." />
      <Card>
        {pending.isLoading ? <div className="p-4"><Skeleton className="h-24" /></div> : (
          <ul className="divide-y">
            {pending.data?.length === 0 && <EmptyState title="Nothing is waiting for approval" />}
            {pending.data?.map((a) => (
              <li key={a.id}>
                <button onClick={() => nav(`/agreements/${a.id}?tab=approvals`)} className="flex w-full flex-wrap items-center gap-3 px-5 py-3 text-left hover:bg-slate-50">
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium">{a.title}</span>
                    <span className="text-xs text-slate-500">{a.agreement_code} · Reviewer: {a.assigned_reviewer?.full_name ?? "Unassigned"}</span>
                  </span>
                  <RiskBadge level={a.risk_level} score={a.risk_score} />
                  {a.blockers.length > 0 ? <Badge tone="amber">{a.blockers.length} item(s) blocking</Badge> : <Badge tone="green">Ready</Badge>}
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
