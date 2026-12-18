/** Tracker: objections, open comments, obligations and renewals across every contract the user may open. */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Badge, Button, Card, DataTable, EmptyState, ErrorState, PageHeader, Skeleton, type Column } from "@/components/ui";
import { ResolutionBadge } from "@/components/common/domain";
import { FilterChip, SearchBox, Segmented } from "@/components/common/FilterChip";
import { AlertTriangle, CalendarClock, CalendarX2, FileText, GitCompareArrows, MessageSquareText, RefreshCw, ShieldAlert } from "lucide-react";
import { byContract, ContractGroup, FilterBar, ObjectionList, ObligationList, REASON, StartCycleDialog, StatStrip, TRACKING_KEYS } from "@/components/common/tracking";
import { api } from "@/services/api";
import { useAction } from "@/hooks";
import type { OpenCommentItem, RenewalItem } from "@/types";
import { fmtDate } from "@/utils/format";

const WRAP = "mx-auto max-w-[1400px] p-4 sm:p-6";

export function ObjectionsPage() {
  return <div className={WRAP}><PageHeader title="Objections" description="Points that Finance, Compliance or another department does not accept. An open objection blocks approval until Legal accepts or overrules it." /><ObjectionList /></div>;
}

export function ObligationsPage() {
  return <div className={WRAP}><PageHeader title="Obligations" description="What each approved contract requires, who is responsible and when it is due. Owners are reminded before the date and when it has passed." /><ObligationList /></div>;
}

export function OpenCommentsPage() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const q = useQuery({ queryKey: ["tracker-comments"], queryFn: () => api.get<OpenCommentItem[]>("/tracker/comments") });
  const mark = useAction((id: string) => api.post(`/comments/${id}/objection`), { success: "Now tracked as an objection", invalidate: TRACKING_KEYS });
  const s = search.toLowerCase();
  const all = q.data ?? [];
  const rows = all.filter((c) => (!status || c.status === status) && (!s || `${c.text} ${c.reviewer} ${c.agreement.title} ${c.agreement.agreement_code}`.toLowerCase().includes(s)));
  return (
    <div className={WRAP}>
      <PageHeader title="Open comments" description="Reviewer comments that are not yet addressed in the current version of each contract. If a comment is a real objection, track it as one so it needs a decision." />
      <div className="space-y-4">
        <StatStrip loading={q.isLoading} items={[
          { label: "Open comments", value: all.length, icon: <MessageSquareText />, tone: "blue", hint: "Not yet addressed" },
          { label: "Required", value: all.filter((c) => c.is_mandatory).length, icon: <ShieldAlert />, tone: "red", hint: "Must be fixed before approval" },
          { label: "Conflicting", value: all.filter((c) => /conflict/i.test(c.status)).length, icon: <GitCompareArrows />, tone: "amber", hint: "Reviewers disagree" },
          { label: "Contracts affected", value: new Set(all.map((c) => c.agreement.id)).size, icon: <FileText />, tone: "slate", hint: "With at least one open comment" },
        ]} />
        <FilterBar><SearchBox className="w-72" value={search} onChange={setSearch} placeholder="Search comments or contracts" />
          <FilterChip label="Status" value={status} onChange={setStatus} options={[...new Set(all.map((c) => c.status))].map((x) => ({ value: x, label: x }))} />
          <span className="ml-auto pr-2 text-xs text-slate-500">{rows.length} of {all.length} shown</span></FilterBar>
        {q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : q.isLoading ? <Skeleton className="h-40" />
          : rows.length === 0 ? <Card><EmptyState icon={<MessageSquareText className="h-6 w-6" />} title={all.length ? "No comments match" : "No open comments"} /></Card>
          : byContract(rows).map((g) => (
            <ContractGroup key={g.a.id} a={g.a} tab="openpoints" count={g.items.length} noun="open comment">
              {g.items.map((c) => (
                <div key={c.comment_id} className="flex flex-wrap items-start gap-x-5 gap-y-2 px-5 py-3.5">
                  <span className="w-20 shrink-0 pt-0.5">{c.clause_ref ? <Badge>Clause {c.clause_ref}</Badge> : <span className="text-xs text-slate-400">No clause</span>}</span>
                  <div className="min-w-[16rem] flex-1">
                    <p className="text-sm text-slate-900">{c.text}</p>
                    <p className="mt-0.5 text-xs text-slate-500">{c.reviewer}{c.department && ` · ${c.department}`}{c.commented_at && ` · ${fmtDate(c.commented_at)}`}</p>
                  </div>
                  <div className="flex w-52 shrink-0 flex-wrap gap-1"><ResolutionBadge status={c.status} />{c.is_mandatory && <Badge tone="red">Required</Badge>}</div>
                  <div className="w-40 shrink-0 text-right">{c.can_mark && <Button size="sm" variant="secondary" disabled={mark.isPending} onClick={() => mark.mutate(c.comment_id)}>Track as objection</Button>}</div>
                </div>))}
            </ContractGroup>))}
      </div>
    </div>
  );
}

const SECTIONS: { state: RenewalItem["state"]; hint: string; dot: string; action: boolean }[] = [
  { state: "due", hint: "Decide before the date shown", dot: "bg-red-500", action: true },
  { state: "ended", hint: "The end date has passed", dot: "bg-red-500", action: true },
  { state: "in_review", hint: "Back in review for renewal", dot: "bg-purple-500", action: true },
  { state: "upcoming", hint: "Nothing to do yet", dot: "bg-emerald-500", action: false },
  { state: "no_end_date", hint: "Add the end date to get reminders", dot: "bg-amber-500", action: false },
  { state: "not_renewing", hint: "Will not be renewed", dot: "bg-slate-400", action: false },
];

const STATE: Record<RenewalItem["state"], { label: string; tone: "neutral" | "blue" | "green" | "amber" | "red" | "purple" }> = {
  due: { label: "Decision due", tone: "red" }, in_review: { label: "In review", tone: "purple" }, upcoming: { label: "Not due yet", tone: "green" },
  not_renewing: { label: "Not renewing", tone: "neutral" }, ended: { label: "Ended", tone: "red" }, no_end_date: { label: "No end date", tone: "amber" },
};

export function RenewalsPage() {
  const nav = useNavigate();
  const [show, setShow] = useState<"action" | "all">("action");
  const [start, setStart] = useState<{ r: RenewalItem; reason: "renewal" | "amendment" } | null>(null);
  const q = useQuery({ queryKey: ["renewals"], queryFn: () => api.get<{ items: RenewalItem[]; can_start: boolean }>("/renewals") });
  const items = q.data?.items ?? [];
  const action = items.filter((r) => ["due", "in_review", "ended"].includes(r.state));
  const cols: Column<RenewalItem>[] = [
    { key: "a", header: "Contract", className: "w-[36%]", cell: (r) => <div><p className="font-medium text-slate-900">{r.agreement.title}</p><p className="text-xs text-slate-500">{r.agreement.agreement_code} · {r.agreement.counterparty}</p></div> },
    { key: "s", header: "Review", className: "w-[16%]", cell: (r) => r.cycle ? <span className="text-xs text-slate-600">{REASON[r.cycle.reason]}: {r.agreement.status_label}</span> : <span className="text-xs text-slate-400">—</span> },
    { key: "e", header: "Ends", className: "w-[14%]", cell: (r) => r.agreement.expiry_date ? <div><p>{fmtDate(r.agreement.expiry_date)}</p><p className="text-xs text-slate-500">{(r.days_left ?? 0) >= 0 ? `${r.days_left} day${r.days_left === 1 ? "" : "s"} left` : `${-(r.days_left ?? 0)} day${r.days_left === -1 ? "" : "s"} ago`}</p></div> : "—" },
    { key: "t", header: "Renews by itself", className: "w-[12%]", cell: (r) => (r.agreement.renewal_type === "automatic" ? "Yes" : r.agreement.renewal_type ? "No" : "Not known") },
    { key: "d", header: "Decide by", cell: (r) => <div><p>{fmtDate(r.decide_by)}</p>{!r.agreement.dates_verified && r.agreement.expiry_date && <Badge tone="amber">Dates not checked</Badge>}</div> },
    ...(q.data?.can_start ? [{ key: "x", header: "", cell: (r: RenewalItem) => (
      <div onClick={(e) => e.stopPropagation()} className="flex justify-end">
        {r.state === "in_review" ? <Button size="sm" variant="secondary" onClick={() => nav(`/agreements/${r.id}`)}>Open review</Button>
          : <Button size="sm" variant={r.state === "due" ? "primary" : "secondary"} onClick={() => setStart({ r, reason: "renewal" })}>Start renewal</Button>}</div>) }] : []),
  ];
  return (
    <div className={WRAP}>
      <PageHeader title="Renewals" description="Every approved contract, with the last day to decide on its renewal. When a renewal is due and Legal has checked the dates, the contract goes back into review by itself." />
      <div className="space-y-4">
        <StatStrip loading={q.isLoading} items={[
          { label: "Decision due", value: items.filter((r) => r.state === "due").length, icon: <AlertTriangle />, tone: "red", hint: "Decide now" },
          { label: "In review", value: items.filter((r) => r.state === "in_review").length, icon: <RefreshCw />, tone: "purple", hint: "Renewal being reviewed" },
          { label: "Coming up", value: items.filter((r) => r.state === "upcoming").length, icon: <CalendarClock />, tone: "green", hint: "Not due yet" },
          { label: "Dates not checked", value: items.filter((r) => !r.agreement.dates_verified && r.agreement.expiry_date).length, icon: <CalendarX2 />, tone: "amber", hint: "Legal should confirm the dates" },
        ]} />
        <FilterBar><Segmented label="Contracts shown" value={show} onChange={setShow} options={[["action", `Needs action (${action.length})`], ["all", `All (${items.length})`]]} /></FilterBar>
        {q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : q.isLoading ? <Skeleton className="h-40" />
          : !(show === "all" ? items : action).length ? <Card><EmptyState icon={<CalendarClock className="h-6 w-6" />} title={items.length ? "No renewal needs action now" : "No approved contracts yet"} /></Card>
          : SECTIONS.filter((x) => show === "all" || x.action).map((x) => {
            const list = items.filter((r) => r.state === x.state);
            return list.length > 0 && (
              <Card key={x.state} className="overflow-hidden">
                <div className="flex items-center gap-3 border-b border-slate-200 bg-slate-50 px-5 py-3">
                  <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${x.dot}`} />
                  <div className="min-w-0 flex-1"><p className="text-[0.9375rem] font-semibold text-slate-900">{STATE[x.state].label}</p><p className="text-xs text-slate-500">{x.hint}</p></div>
                  <span className="rounded-full bg-white px-2.5 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-slate-200">{list.length} contract{list.length === 1 ? "" : "s"}</span>
                </div>
                <DataTable columns={cols} rows={list} onRowClick={(r) => nav(`/agreements/${r.id}`)} />
              </Card>);
          })}
      </div>
      {start && <StartCycleDialog agreementId={start.r.id} title={start.r.agreement.title} reason={start.reason} onClose={() => setStart(null)} />}
    </div>
  );
}
