import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Play, CheckCircle2 } from "lucide-react";
import { Badge, Button, Card, DataTable, PageHeader, type Column } from "@/components/ui";
import { Segmented } from "@/components/common/FilterChip";
import { RiskBadge, StatusBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { useAction } from "@/hooks";
import { useAuth } from "@/services/auth";
import type { Agreement, User } from "@/types";
import { fmtDate } from "@/utils/format";

interface Assignment { id: string; agreement: Agreement; reviewer: User; role: string; status: string; due_date: string | null; overdue: boolean; escalated: boolean; notes: string }

export default function MyReviews() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [status, setStatus] = useState("pending,in_progress");
  const [scope, setScope] = useState<"mine" | "all">("mine");
  const q = useQuery({ queryKey: ["assignments", status, scope], queryFn: () => api.get<Assignment[]>(`/review-assignments?mine=${scope === "mine"}&status=${status}`) });
  const upd = useAction((v: { id: string; status: string }) => api.patch(`/review-assignments/${v.id}`, { status: v.status }), { success: "Task updated", invalidate: [["assignments"], ["dashboard"]] });
  const cols: Column<Assignment>[] = [
    { key: "a", header: "Agreement", cell: (a) => <div><p className="font-medium">{a.agreement.title}</p><p className="text-xs text-slate-500">{a.agreement.agreement_code} · v{a.agreement.current_version}</p></div> },
    { key: "role", header: "Review role", cell: (a) => a.role },
    ...(scope === "all" ? [{ key: "rev", header: "Reviewer", cell: (a: Assignment) => a.reviewer.full_name }] : []),
    { key: "risk", header: "Risk", cell: (a) => <RiskBadge level={a.agreement.risk_level} score={a.agreement.risk_score} /> },
    { key: "stage", header: "Agreement stage", cell: (a) => <StatusBadge status={a.agreement.status} label={a.agreement.status_label} /> },
    { key: "due", header: "Due", cell: (a) => <span className={a.overdue ? "flex items-center gap-1 font-semibold text-risk-high" : ""}>{a.overdue && <AlertTriangle className="h-3.5 w-3.5" />}{fmtDate(a.due_date)}</span> },
    { key: "st", header: "Task", cell: (a) => <div className="flex gap-1"><StatusBadge status={a.status} />{a.escalated && <Badge tone="red">Escalated</Badge>}</div> },
    { key: "act", header: "", cell: (a) => (
      <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
        {a.status === "pending" && <Button size="sm" variant="secondary" onClick={() => upd.mutate({ id: a.id, status: "in_progress" })}><Play /> Start</Button>}
        {a.status === "in_progress" && <Button size="sm" variant="secondary" onClick={() => upd.mutate({ id: a.id, status: "completed" })}><CheckCircle2 /> Complete</Button>}
      </div>) },
  ];
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="My reviews" description="Contracts assigned to you, with their due dates. Click Start when you begin and Complete when you finish. Late tasks are flagged to the Legal Admin automatically."
        actions={<>
          {can("workflow.assign") && <Segmented label="Scope" value={scope} onChange={setScope} options={[["mine", "Assigned to me"], ["all", "Everyone"]]} />}
          <Segmented label="Status" value={status} onChange={setStatus} options={[["pending,in_progress", "Open"], ["completed", "Completed"], ["", "All"]]} />
        </>} />
      <Card><DataTable columns={cols} rows={q.data ?? []} loading={q.isLoading} onRowClick={(a) => nav(`/agreements/${a.agreement.id}`)} rowClassName={(a) => (a.overdue ? "bg-red-50/40" : "")} /></Card>
    </div>
  );
}
