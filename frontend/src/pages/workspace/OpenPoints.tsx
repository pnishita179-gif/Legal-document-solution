import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, LocateFixed } from "lucide-react";
import { Badge, Button, Card, EmptyState, ErrorState, Skeleton } from "@/components/ui";
import { ResolutionBadge } from "@/components/common/domain";
import { FilterChip, Segmented } from "@/components/common/FilterChip";
import { api } from "@/services/api";
import { cn } from "@/utils/format";

type OpenComment = { comment_id: string; reviewer: string; department: string | null; text: string; raised_in_version: number | null;
  status: string | null; verified?: boolean; explanation?: string; conflict?: boolean; replies?: number };
type Change = { id: string; type: string; label: string; text: string; author: string; significant?: boolean };
type PrevChange = Change & { outcome: "accepted" | "rejected" | "pending" | "rewritten"; explanation: string };
type Moved = OpenComment & { from_clause: string; to_clause: string; from_version: number | null };
type ClauseGroup = { clause_ref: string | null; title: string; category: string | null; in_this_version: boolean; open_count: number;
  open_comments: OpenComment[]; pending_changes: Change[]; previous_changes: PrevChange[]; moved_comments: Moved[] };
type OpenPointsData = { version: number; previous_version: number | null; clauses: ClauseGroup[]; notes: string[];
  totals: { clauses_with_open_points: number; open_comments: number; pending_changes: number; moved_comments: number;
    previous_changes: Record<PrevChange["outcome"], number> } };

const OUTCOME: Record<PrevChange["outcome"], { label: string; tone: "green" | "red" | "amber" | "neutral" }> = {
  accepted: { label: "Accepted", tone: "green" }, rejected: { label: "Rejected", tone: "red" },
  pending: { label: "Still pending", tone: "amber" }, rewritten: { label: "Rewritten — check", tone: "neutral" },
};
const isInsert = (t: string) => t === "insertion" || t === "move_to";

function Stat({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <div className="rounded-xl border border-slate-200/80 bg-white px-4 py-3">
      <p className={cn("text-xl font-bold tabular-nums text-slate-900", tone)}>{value}</p>
      <p className="text-xs text-slate-500">{label}</p>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-slate-400">{title}</p>
      {children}
    </div>
  );
}

export function OpenPointsTab({ agreementId, versionId, clauseMap, onLocate }:
  { agreementId: string; versionId: string; clauseMap: Record<string, string[]>; onLocate: (ids: string[]) => void }) {
  const [show, setShow] = useState<"open" | "all">("open");
  const [dept, setDept] = useState("");
  const q = useQuery({ queryKey: ["open-points", agreementId, versionId],
    queryFn: () => api.get<OpenPointsData>(`/agreements/${agreementId}/open-points?version_id=${versionId}`) });
  const d = q.data;

  const departments = useMemo(() => [...new Set((d?.clauses ?? []).flatMap((g) => g.open_comments.map((c) => c.department ?? "")).filter(Boolean))].sort(), [d]);
  const groups = useMemo(() => (d?.clauses ?? [])
    .map((g) => dept ? { ...g, open_comments: g.open_comments.filter((c) => c.department === dept), pending_changes: [], previous_changes: [], moved_comments: g.moved_comments.filter((c) => c.department === dept) } : g)
    .filter((g) => dept ? g.open_comments.length + g.moved_comments.length > 0
      : show === "all" ? g.open_count + g.previous_changes.length + g.moved_comments.length > 0 : g.open_count > 0), [d, show, dept]);

  if (q.isError) return <div className="p-4"><ErrorState error={q.error} onRetry={() => q.refetch()} /></div>;
  if (!d) return <div className="space-y-3 p-4"><Skeleton className="h-20" /><Skeleton className="h-40" /><Skeleton className="h-40" /></div>;
  const pc = d.totals.previous_changes;
  const prevTotal = pc.accepted + pc.rejected + pc.pending + pc.rewritten;

  return (
    <div className="space-y-4 p-4">
      <div>
        <h2 className="text-base font-semibold text-slate-900">Open points by clause · v{d.version}</h2>
        <p className="text-[0.8125rem] text-slate-500">Every reviewer comment and tracked change that still needs action, from all versions, in one list per clause.</p>
      </div>

      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        <Stat label="Clauses with open points" value={d.totals.clauses_with_open_points} />
        <Stat label="Open comments" value={d.totals.open_comments} tone={d.totals.open_comments ? "text-amber-700" : undefined} />
        <Stat label="Pending tracked changes" value={d.totals.pending_changes} />
        <Stat label="Comments now in another clause" value={d.totals.moved_comments} />
      </div>

      {d.previous_version != null && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200/80 bg-slate-50 px-4 py-3 text-[0.8125rem] text-slate-700">
          <span className="font-medium">Tracked changes from v{d.previous_version}:</span>
          {prevTotal === 0 ? <span className="text-slate-500">v{d.previous_version} had no tracked changes in its file.</span> : <>
            <Badge tone="green">{pc.accepted} accepted</Badge><Badge tone="red">{pc.rejected} rejected</Badge>
            {pc.pending > 0 && <Badge tone="amber">{pc.pending} still pending</Badge>}
            {pc.rewritten > 0 && <Badge>{pc.rewritten} rewritten — check</Badge>}
            <span className="text-xs text-slate-500">in v{d.version}</span></>}
        </div>)}

      <div className="flex flex-wrap items-center gap-2">
        <Segmented value={show} onChange={setShow} options={[["open", "Open points only"], ["all", "All clauses with activity"]]} label="Show" />
        {departments.length > 0 && <FilterChip label="Team" value={dept} onChange={setDept} options={departments.map((x) => ({ value: x, label: x }))} />}
      </div>

      {groups.length === 0 ? (
        <EmptyState title={show === "open" ? "No open points" : "Nothing to show"}
          description={show === "open" ? "Every reviewer comment has been addressed and no tracked changes are waiting. Switch to “All clauses with activity” to see what was accepted or rejected." : "No comments or tracked changes in this version."} />
      ) : groups.map((g) => {
        const ids = g.clause_ref ? clauseMap[g.clause_ref] : undefined;
        return (
          <Card key={g.clause_ref ?? "none"} className="overflow-hidden">
            <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
              {g.clause_ref && <Badge>Clause {g.clause_ref}</Badge>}
              <p className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-900">{g.title}</p>
              {!g.in_this_version && g.clause_ref && <Badge tone="amber">Not in v{d.version}</Badge>}
              {g.open_count > 0 ? <Badge tone="amber">{g.open_count} open</Badge> : <Badge tone="green">Nothing open</Badge>}
              {ids?.length ? <Button size="iconSm" variant="ghost" aria-label={`Show clause ${g.clause_ref} in the document`} onClick={() => onLocate(ids)}><LocateFixed /></Button> : null}
            </div>
            <div className="space-y-4 px-4 py-3">
              {g.open_comments.length > 0 && <Section title="Open comments">
                {g.open_comments.map((c) => (
                  <div key={c.comment_id} className="rounded-lg border border-slate-100 bg-slate-50/60 px-3 py-2">
                    <div className="flex flex-wrap items-center gap-1.5 text-xs">
                      <span className="font-medium text-slate-800">{c.reviewer}</span>
                      {c.department && <Badge>{c.department}</Badge>}
                      {c.raised_in_version != null && <span className="text-slate-400">raised in v{c.raised_in_version}</span>}
                      <span className="ml-auto flex items-center gap-1.5">{c.conflict && <Badge tone="purple">Conflicts with another team</Badge>}{c.status && <ResolutionBadge status={c.status} />}{c.verified && <Badge tone="blue">Verified</Badge>}</span>
                    </div>
                    <p className="mt-1 text-[0.8125rem] text-slate-700">{c.text}</p>
                    {c.explanation && <p className="mt-1 text-xs text-slate-500">{c.explanation}</p>}
                  </div>))}
              </Section>}

              {g.pending_changes.length > 0 && <Section title={`Tracked changes waiting in v${d.version}`}>
                {g.pending_changes.map((t) => (
                  <div key={t.id} className="flex items-start gap-2 text-[0.8125rem]">
                    <Badge tone={isInsert(t.type) ? "green" : "red"} className="shrink-0">{t.label}</Badge>
                    <span className={cn("min-w-0 flex-1", isInsert(t.type) ? "ins" : "del")}>{t.text}</span>
                    <span className="shrink-0 text-xs text-slate-400">{t.author}</span>
                  </div>))}
              </Section>}

              {g.previous_changes.length > 0 && <Section title={`What happened to v${d.previous_version}'s tracked changes`}>
                {g.previous_changes.map((t) => (
                  <div key={t.id} className="flex items-start gap-2 text-[0.8125rem]" title={t.explanation}>
                    <Badge tone={OUTCOME[t.outcome].tone} className="w-28 shrink-0 justify-center">{OUTCOME[t.outcome].label}</Badge>
                    <span className="shrink-0 text-xs text-slate-500">{t.label}</span>
                    <span className={cn("min-w-0 flex-1", isInsert(t.type) ? "ins" : "del")}>{t.text}</span>
                    <span className="shrink-0 text-xs text-slate-400">{t.author}</span>
                  </div>))}
              </Section>}

              {g.moved_comments.length > 0 && <Section title="Comments that moved here from another clause">
                {g.moved_comments.map((c) => (
                  <div key={c.comment_id} className="rounded-lg border border-dashed border-slate-200 px-3 py-2 text-[0.8125rem]">
                    <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
                      <span className="font-medium text-slate-800">{c.reviewer}</span>{c.department && <Badge>{c.department}</Badge>}
                      <span>raised on clause {c.from_clause}{c.from_version != null && ` in v${c.from_version}`}</span>
                      <ArrowRight className="h-3 w-3" /><span>now clause {c.to_clause}</span>
                      {c.status && <span className="ml-auto"><ResolutionBadge status={c.status} /></span>}
                    </div>
                    <p className="mt-1 text-slate-700">{c.text}</p>
                  </div>))}
              </Section>}
            </div>
          </Card>);
      })}

      <ul className="space-y-0.5 text-xs text-slate-400">{d.notes.map((n) => <li key={n}>{n}</li>)}</ul>
    </div>
  );
}
