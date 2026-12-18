import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { Badge, Button, Card, EmptyState, PageHeader, Skeleton } from "@/components/ui";
import { RiskBadge } from "@/components/common/domain";
import { Segmented } from "@/components/common/FilterChip";
import { ApprovalChainView } from "@/components/common/ApprovalChain";
import { api } from "@/services/api";
import type { Agreement, ApprovalChain, Blocker } from "@/types";

type Row = Agreement & { blockers: Blocker[]; approval_chain: ApprovalChain; my_signoff: boolean };

export default function Approvals() {
  const nav = useNavigate();
  const pending = useQuery({ queryKey: ["approvals-pending"], queryFn: () => api.get<Row[]>("/approvals/pending") });
  const [view, setView] = useState<"all" | "mine">("all");
  const isMine = (a: Row) => a.my_signoff || (a.approval_chain.can_give_final && a.approval_chain.ready_for_final);
  const rows = (pending.data ?? []).filter((a) => view === "all" || isMine(a));
  const mineCount = (pending.data ?? []).filter(isMine).length;
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Waiting for approval"
        description="Contracts whose review is complete. Finance and the business owner sign off first; then the Legal Head gives the final approval. A highlighted card is waiting for you." />
      <Segmented className="mb-4 w-fit" label="Show" value={view} onChange={setView}
        options={[["all", `All (${pending.data?.length ?? 0})`], ["mine", `Waiting for me (${mineCount})`]]} />
      {pending.isLoading ? <Card className="p-4"><Skeleton className="h-24" /></Card> : rows.length === 0 ? (
        <Card><EmptyState title={view === "mine" ? "Nothing is waiting for you" : "Nothing is waiting for approval"} /></Card>
      ) : (
        <div className="space-y-3">{rows.map((a) => {
          const forMe = isMine(a);
          return (
            <Card key={a.id} className={forMe ? "border-primary/40 ring-1 ring-primary/20" : ""}>
              <div className="flex flex-wrap items-center gap-3 border-b px-5 py-3">
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium">{a.title}</span>
                  <span className="text-xs text-slate-500">{a.agreement_code} · {a.department ?? "No department"} · Reviewer: {a.assigned_reviewer?.full_name ?? "Unassigned"}</span>
                </span>
                {forMe && <Badge tone="blue">{a.my_signoff ? "Your sign-off" : "Ready for your final approval"}</Badge>}
                <RiskBadge level={a.risk_level} score={a.risk_score} />
                {a.blockers.length > 0 ? <Badge tone="amber">{a.blockers.length} open item(s)</Badge> : <Badge tone="green">No open items</Badge>}
                <Button size="sm" variant="secondary" onClick={() => nav(`/agreements/${a.id}?tab=approvals`)}><ExternalLink /> Open</Button>
              </div>
              <div className="px-5 py-3"><ApprovalChainView agreementId={a.id} chain={a.approval_chain} compact /></div>
            </Card>);
        })}</div>
      )}
    </div>
  );
}
