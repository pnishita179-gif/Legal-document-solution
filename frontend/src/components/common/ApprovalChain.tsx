import { useState } from "react";
import { ArrowRight, Check, CircleDashed, CornerUpLeft, Crown, SkipForward } from "lucide-react";
import { Badge, Button, Dialog, Field, Textarea } from "@/components/ui";
import { useAction } from "@/hooks";
import { api } from "@/services/api";
import type { ApprovalChain as Chain, ApprovalTask } from "@/types";
import { cn, fmtDate } from "@/utils/format";

const STATUS: Record<ApprovalTask["status"], { label: string; tone: "neutral" | "green" | "amber" | "red" | "blue" }> = {
  pending: { label: "Waiting", tone: "amber" }, approved: { label: "Signed off", tone: "green" },
  changes_requested: { label: "Asked for changes", tone: "red" }, skipped: { label: "Skipped", tone: "neutral" }, cancelled: { label: "Cancelled", tone: "neutral" },
};

const who = (t: ApprovalTask) => t.approver?.full_name ?? (t.is_final ? "Legal Head" : `Any ${t.approver_role === "Department User" ? "business owner" : t.approver_role}`);

/** Finance and business owner sign-offs, then the Legal Head's final approval (SOW: "The Legal team gives the final approval"). */
export function ApprovalChainView({ agreementId, chain, compact = false }: { agreementId: string; chain: Chain; compact?: boolean }) {
  const [act, setAct] = useState<{ task: ApprovalTask; decision: "approve" | "changes_requested" | "skip" } | null>(null);
  const [comment, setComment] = useState("");
  const decide = useAction(() => api.post(`/agreements/${agreementId}/approval-tasks/${act!.task.id}`, { decision: act!.decision, comment }), {
    success: act?.decision === "approve" ? "Signed off" : act?.decision === "skip" ? "Sign-off skipped" : "Changes requested: the agreement went back for review",
    invalidate: [["approval-chain"], ["approvals-pending"], ["agreement"], ["approvals"]],
    onSuccess: () => { setAct(null); setComment(""); },
  });
  if (!chain.tasks.length) return <p className="text-sm text-slate-500">The sign-offs start when the reviewer sends the contract for approval.</p>;
  const signoffs = chain.tasks.filter((t) => !t.is_final);
  const final = chain.tasks.find((t) => t.is_final);
  const needsComment = act?.decision !== "approve";
  return (
    <>
      <div className={cn("flex flex-wrap items-stretch gap-2", compact && "text-xs")}>
        <div className="flex flex-wrap gap-2">{signoffs.map((t) => <Step key={t.id} t={t} compact={compact} onAct={(decision) => setAct({ task: t, decision })} />)}</div>
        {final && <><ArrowRight className="h-4 w-4 self-center text-slate-300" /><Step t={final} compact={compact} final ready={chain.ready_for_final} /></>}
      </div>
      <Dialog open={!!act} onOpenChange={(o) => { if (!o) setAct(null); }}
        title={act ? `${act.decision === "approve" ? "Sign off" : act.decision === "skip" ? "Skip" : "Ask for changes"}: ${act.task.step_name}` : ""}
        description={act?.decision === "changes_requested" ? "The contract goes back to the reviewer, and every sign-off starts again on the next version."
          : act?.decision === "skip" ? "Use this when the contract is within the Legal team's delegated authority. Your reason is kept in the audit trail." : undefined}
        footer={<><Button variant="secondary" onClick={() => setAct(null)}>Cancel</Button>
          <Button variant={act?.decision === "changes_requested" ? "danger" : "primary"} loading={decide.isPending} disabled={needsComment && !comment.trim()} onClick={() => decide.mutate(undefined)}>Confirm</Button></>}>
        <Field label={needsComment ? "Reason" : "Comment (optional)"} required={needsComment}>
          <Textarea value={comment} onChange={(e) => setComment(e.target.value)} placeholder={act?.decision === "changes_requested" ? "What must change before you can sign off?" : ""} />
        </Field>
      </Dialog>
    </>
  );
}

function Step({ t, compact, final, ready, onAct }: { t: ApprovalTask; compact: boolean; final?: boolean; ready?: boolean; onAct?: (d: "approve" | "changes_requested" | "skip") => void }) {
  const st = STATUS[t.status];
  const icon = t.status === "approved" ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : t.status === "skipped" ? <SkipForward className="h-3.5 w-3.5 text-slate-400" />
    : t.status === "changes_requested" ? <CornerUpLeft className="h-3.5 w-3.5 text-rose-600" /> : final ? <Crown className="h-3.5 w-3.5 text-amber-600" /> : <CircleDashed className="h-3.5 w-3.5 text-amber-600" />;
  return (
    <div className={cn("min-w-[13rem] rounded-xl border bg-white p-3", t.can_sign && "border-primary ring-2 ring-primary/20", final && "bg-slate-50")}>
      <div className="flex items-center gap-1.5 text-[0.8125rem] font-semibold">{icon}{t.step_name}</div>
      <p className="mt-0.5 text-xs text-slate-500">{who(t)}</p>
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
        <Badge tone={final && t.status === "pending" && !ready ? "neutral" : st.tone}>{final && t.status === "pending" ? (ready ? "Ready for final approval" : "After the sign-offs") : st.label}</Badge>
        {t.decided_at && t.status !== "pending" && <span className="text-[0.6875rem] text-slate-400">{t.decided_by} · {fmtDate(t.decided_at)}</span>}
      </div>
      {!compact && t.comment && <p className="mt-1.5 text-xs text-slate-600">“{t.comment}”</p>}
      {(t.can_sign || t.can_skip) && onAct && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {t.can_sign && <Button size="sm" onClick={() => onAct("approve")}>Sign off</Button>}
          {t.can_sign && <Button size="sm" variant="secondary" onClick={() => onAct("changes_requested")}>Ask for changes</Button>}
          {t.can_skip && !t.can_sign && <Button size="sm" variant="ghost" onClick={() => onAct("skip")}><SkipForward /> Skip</Button>}
        </div>)}
    </div>
  );
}
