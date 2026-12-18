import { useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Archive, CalendarClock, ChevronDown, Download, FileBarChart, FilePen, GitCompare, Loader2, PanelLeft, PanelRight, RefreshCw, Search, Trash2, Upload, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, ConfirmDialog, Dialog, EmptyState, ErrorState, Field, Input, Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger, Progress, Select, Skeleton, TabPanel, Tabs, Textarea } from "@/components/ui";
import { ModeBadge, ResolutionBadge, RiskBadge, StatusBadge } from "@/components/common/domain";
import ResolutionTable, { useResolutions } from "@/components/common/ResolutionTable";
import { api, ApiError, downloadFile } from "@/services/api";
import { useAction, useUsers } from "@/hooks";
import type { AgreementDetail, Blocker, DocContent, Risk } from "@/types";
import { cn, fmtDate, titleCase } from "@/utils/format";
import { CycleBanner, ObjectionList, ObligationList, StartCycleDialog } from "@/components/common/tracking";
import DocumentViewer from "./DocumentViewer";
import { DetailsTab, RelatedTab, SignedCheckTab } from "./PharmaPanels";
import { ClauseBankCheckTab } from "./ClauseBankCheck";
import { OpenPointsTab } from "./OpenPoints";
import { ActivityTab, ApprovalsTab, ClausesTab, CommentsTab, OverviewTab, RisksTab, SummaryTab, TemplateTab, TrackChangesTab, VersionsTab } from "./Panels";

const NEXT: Record<string, { to: string; label: string; variant?: "primary" | "secondary" | "danger" | "success"; needsComment?: boolean }[]> = {
  ai_review_completed: [{ to: "under_review", label: "Start review" }],
  assigned_for_legal_review: [{ to: "under_review", label: "Start review" }],
  under_review: [{ to: "awaiting_approval", label: "Request approval" }, { to: "changes_requested", label: "Request changes", variant: "secondary", needsComment: true }, { to: "rejected", label: "Reject", variant: "danger", needsComment: true }],
  changes_requested: [{ to: "under_review", label: "Resume review", variant: "secondary" }],
  re_analysis: [{ to: "under_review", label: "Review revision" }, { to: "awaiting_approval", label: "Request approval", variant: "secondary" }, { to: "changes_requested", label: "Request changes", variant: "secondary", needsComment: true }],
  awaiting_approval: [{ to: "approved", label: "Final approval", variant: "success" }, { to: "changes_requested", label: "Request changes", variant: "secondary", needsComment: true }, { to: "rejected", label: "Reject", variant: "danger", needsComment: true }],
  rejected: [{ to: "under_review", label: "Reopen review", variant: "secondary" }],
};

function WorkflowBar({ ag, setTab }: { ag: AgreementDetail; setTab?: (t: string) => void }) {
  const qc = useQueryClient();
  const [pending, setPending] = useState<{ to: string; label: string; needsComment?: boolean } | null>(null);
  const [comment, setComment] = useState("");
  const [blockers, setBlockers] = useState<Blocker[] | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (to: string, override = false) => {
    setBusy(true);
    try {
      await api.post(`/agreements/${ag.id}/transition`, { to_status: to, comment, override_warnings: override });
      toast.success(`Moved to ${titleCase(to)}`);
      setPending(null); setComment(""); setBlockers(null);
      qc.invalidateQueries({ queryKey: ["agreement"] }); qc.invalidateQueries({ queryKey: ["approvals"] }); qc.invalidateQueries({ queryKey: ["agreements"] });
      ["approval-chain", "objections", "renewals", "cycles", "dashboard"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && (e.details as any)?.blockers) setBlockers((e.details as any).blockers);
      else if (e instanceof ApiError && e.status === 409 && (e.details as any)?.pending_signoffs) { toast.error((e as Error).message); setPending(null); setTab?.("approvals"); }
      else if (e instanceof ApiError && e.status === 409 && (e.details as any)?.needs_new_end_date) { toast.error((e as Error).message); setPending(null); document.getElementById("new-end")?.focus(); }
      else toast.error((e as Error).message);
    } finally { setBusy(false); }
  };
  const acts = (NEXT[ag.status] ?? []).filter((a) => (a.to === "approved" || a.to === "rejected") && ag.status === "awaiting_approval" ? ag.capabilities.decide : ag.capabilities.transition || ag.capabilities.decide);
  if (!acts.length) return null;
  return (
    <>
      {acts.map((a) => <Button key={a.to} size="sm" variant={a.variant ?? "primary"} onClick={() => setPending(a)}>{a.label}</Button>)}
      <Dialog open={!!pending} onOpenChange={(o) => { if (!o) { setPending(null); setBlockers(null); } }} title={pending?.label ?? ""}
        description={pending?.to === "approved" ? "The Legal Head's final approval. Finance and the business owner must have signed off first (see History → Approvals). AI findings are advisory."
          : pending?.to === "awaiting_approval" ? "Finance and the business owner will be asked to sign off; then the Legal Head gives the final approval." : undefined}
        footer={<>
          <Button variant="secondary" onClick={() => setPending(null)}>Cancel</Button>
          {blockers && pending?.to !== "approved" ? <Button variant="danger" loading={busy} onClick={() => pending && run(pending.to, true)}>Proceed with warnings</Button>
            : blockers && pending?.to === "approved" && ag.capabilities.assign ? <Button variant="danger" loading={busy} onClick={() => pending && run(pending.to, true)}>Override & approve (Legal Admin)</Button>
            : !blockers && <Button loading={busy} disabled={pending?.needsComment && !comment.trim()} onClick={() => pending && run(pending.to)}>Confirm</Button>}
        </>}>
        <Field label="Comment" required={pending?.needsComment}><Textarea value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Add context for the audit trail" /></Field>
        {blockers && (
          <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 p-3">
            <p className="flex items-center gap-2 text-sm font-medium text-amber-900"><AlertTriangle className="h-4 w-4" />Unresolved items block this step under the configured approval rules</p>
            <ul className="mt-2 space-y-1 text-[0.8125rem] text-amber-900">{blockers.map((b) => <li key={b.id}>• {b.type === "high_risk" ? "High risk" : `${b.type === "open_objection" ? "Objection" : "Comment"} (${b.author})`}: {b.title} <span className="opacity-70">[{b.status}]</span></li>)}</ul>
          </div>)}
      </Dialog>
    </>
  );
}

function AssignDialog({ ag, open, onOpenChange }: { ag: AgreementDetail; open: boolean; onOpenChange: (o: boolean) => void }) {
  const { data: users } = useUsers();
  const [f, setF] = useState({ reviewer_id: "", role: "Legal Reviewer", due_date: "", notes: "" });
  const assign = useAction(() => api.post("/review-assignments", { agreement_id: ag.id, ...f, due_date: f.due_date || null }), { success: "Reviewer assigned", invalidate: [["agreement"]], onSuccess: () => onOpenChange(false) });
  const roles = ["Legal Reviewer", "Finance Reviewer", "Procurement Reviewer", "Compliance Reviewer"];
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Assign reviewer" footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button disabled={!f.reviewer_id} loading={assign.isPending} onClick={() => assign.mutate(undefined)}>Assign</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Review role"><Select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value, reviewer_id: "" })}>{roles.map((r) => <option key={r}>{r}</option>)}</Select></Field>
        <Field label="Reviewer" required><Select value={f.reviewer_id} onChange={(e) => setF({ ...f, reviewer_id: e.target.value })}><option value="">Select…</option>
          {users?.filter((u) => u.roles.includes(f.role) || u.roles.includes("Legal Admin")).map((u) => <option key={u.id} value={u.id}>{u.full_name} · {u.department}</option>)}</Select></Field>
        <Field label="Due date" hint="Defaults to the configured SLA"><Input type="date" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} /></Field>
        <Field label="Notes"><Input value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
      </div>
      {ag.assignments.length > 0 && <div className="mt-4"><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Current assignments</p>
        <ul className="space-y-1 text-sm">{ag.assignments.map((a) => <li key={a.id} className="flex items-center gap-2">{a.reviewer.full_name} · {a.role} <StatusBadge status={a.status} />{a.escalated && <Badge tone="red">Escalated</Badge>}</li>)}</ul></div>}
    </Dialog>
  );
}

function RightPanel({ ag, versionId, onLocate, setTab }: { ag: AgreementDetail; versionId: string; onLocate: (ids: string[]) => void; setTab: (t: string) => void }) {
  const summary = useQuery({ queryKey: ["summary", versionId, "concise"], queryFn: () => api.get<{ available: boolean; content: Record<string, any>; mode: string }>(`/documents/${versionId}/summary?summary_type=concise`) });
  const risks = useQuery({ queryKey: ["risks", versionId], queryFn: () => api.get<{ findings: Risk[]; score: number }>(`/documents/${versionId}/risks`) });
  const res = useResolutions(ag.id, versionId);
  const top = (risks.data?.findings ?? []).filter((r) => r.review_status !== "dismissed").slice(0, 4);
  return (
    <div className="space-y-4 p-4">
      <section><div className="mb-2 flex items-center justify-between"><h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">AI summary</h4><ModeBadge mode={summary.data?.mode} /></div>
        {summary.isLoading ? <Skeleton className="h-20" /> : summary.data?.available ? <p className="text-[0.8125rem] leading-relaxed text-slate-700">{summary.data.content.purpose}</p> : <p className="text-xs text-slate-400">Not available</p>}
        <Button variant="link" size="sm" onClick={() => setTab("summary")}>Full summary</Button></section>
      <section><div className="mb-2 flex items-center justify-between"><h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Identified risks</h4><Button variant="link" size="sm" onClick={() => setTab("risks")}>All {risks.data?.findings.length ?? ""}</Button></div>
        <div className="space-y-2">{top.map((r) => (
          <button key={r.id} onClick={() => r.source_ref.paragraph_ids?.length ? onLocate(r.source_ref.paragraph_ids) : setTab("risks")} className="flex w-full items-start gap-2 rounded-md border bg-white p-2 text-left hover:border-primary/40">
            <RiskBadge level={r.severity} /><span className="text-[0.8125rem]">{r.title}</span></button>))}
          {top.length === 0 && <p className="text-xs text-slate-400">No open findings</p>}</div></section>
      <section><div className="mb-2 flex items-center justify-between"><h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Were comments addressed?</h4><Button variant="link" size="sm" onClick={() => setTab("resolution")}>Details</Button></div>
        <div className="space-y-1.5">{res.data?.items.slice(0, 6).map((r) => (
          <button key={r.id} onClick={() => setTab("resolution")} className="flex w-full items-start justify-between gap-2 text-left text-[0.8125rem] hover:text-primary">
            <span className="line-clamp-2 text-slate-700">{r.original_comment}</span><ResolutionBadge status={r.effective_status} /></button>))}
          {res.data?.items.length === 0 && <p className="text-xs text-slate-400">No reviewer comments</p>}</div></section>
      <section><h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Suggested next steps</h4>
        <ul className="list-disc space-y-1 pl-4 text-[0.8125rem] text-slate-700">{(summary.data?.content?.next_actions as string[] | undefined)?.map((x, i) => <li key={i}>{x}</li>)}</ul></section>
      {ag.blockers.length > 0 && <section className="rounded-md border border-amber-200 bg-amber-50 p-3"><p className="text-xs font-semibold text-amber-900">{ag.blockers.length} item(s) blocking approval</p>
        <p className="text-xs text-amber-800">High risks, objections or required comments still open.</p>
        {ag.counts.open_objections > 0 && <Button variant="link" size="sm" onClick={() => setTab("objections")}>See {ag.counts.open_objections} open objection{ag.counts.open_objections === 1 ? "" : "s"}</Button>}</section>}
    </div>
  );
}

export default function Workspace() {
  const { id } = useParams<{ id: string }>();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") ?? "viewer";
  const setTab = (t: string) => { const n = new URLSearchParams(params); n.set("tab", t); setParams(n, { replace: true }); };
  // ?para=… (e.g. from the contract comparison) opens the document at that clause
  const [focus, setFocus] = useState<string[]>(() => params.get("para")?.split(",").filter(Boolean) ?? []);
  const [search, setSearch] = useState("");
  const [left, setLeft] = useState(true);
  const [right, setRight] = useState(true);
  const [assign, setAssign] = useState(false);
  const [confirmDel, setConfirmDel] = useState(false);
  const [cycle, setCycle] = useState<"renewal" | "amendment" | null>(null);
  const agQ = useQuery({
    queryKey: ["agreement", id], queryFn: () => api.get<AgreementDetail>(`/agreements/${id}`),
    refetchInterval: (q) => (["queued", "extracting", "ocr_processing", "analyzing"].includes(q.state.data?.latest_job?.status ?? "") ? 1500 : false),
  });
  const ag = agQ.data;
  const [versionId, setVersionId] = useState<string | null>(null);
  const vid = versionId ?? ag?.current_version_id ?? "";
  const content = useQuery({ queryKey: ["content", vid], enabled: !!vid && ag?.latest_job?.status !== "analyzing", queryFn: () => api.get<DocContent>(`/documents/${vid}/content`) });
  const clauseMap = useMemo(() => Object.fromEntries((content.data?.clauses ?? []).map((c) => [c.clause_ref, c.paragraph_ids])), [content.data]);

  const locate = (ids: string[]) => { setFocus(ids); setTab("viewer"); };
  const retry = useAction(() => api.post(`/processing/jobs/${ag!.latest_job!.id}/retry`), { success: "Retry queued", invalidate: [["agreement"]] });
  const reanalyze = useAction(() => api.post(`/documents/${vid}/reanalyze`), { success: "Re-analysis started", invalidate: [["agreement"]] });
  const archive = useAction(() => api.post(`/agreements/${id}/${ag?.is_archived ? "unarchive" : "archive"}`), { success: "Updated", invalidate: [["agreement"], ["agreements"]] });
  const del = useAction(() => api.del(`/agreements/${id}`), { success: "Agreement deleted", onSuccess: () => { qc.invalidateQueries({ queryKey: ["agreements"] }); nav("/agreements"); } });

  if (agQ.isError) return <div className="p-6"><ErrorState error={agQ.error} onRetry={() => agQ.refetch()} /></div>;
  if (!ag) return <div className="space-y-3 p-6"><Skeleton className="h-16" /><Skeleton className="h-[600px]" /></div>;
  const job = ag.latest_job;
  const processing = job && ["queued", "extracting", "ocr_processing", "analyzing"].includes(job.status);
  const version = ag.versions.find((v) => v.id === vid);
  // Each tab groups a few related views. The URL keeps the view name (?tab=risks, ?tab=resolution, …).
  const groups: { value: string; label: string; count?: number; hint?: string; views: [string, string][] }[] = [
    { value: "g-document", hint: "Read the contract. Point at a paragraph to comment or raise a concern.", label: "Document", views: [["viewer", "Read the document"], ["clauses", "List of clauses"]] },
    { value: "g-summary", hint: "What the contract says, in short, and which important clauses are missing.", label: "Summary", views: [["summary", "AI summary"], ["overview", "Key details & missing clauses"]] },
    { value: "g-details", hint: "Brand, product and category, and documents linked to this one.", label: "Details", views: [["details", "Brand & category"], ["related", "Related documents"]] },
    { value: "g-risks", hint: "Problems the AI found. Red ones must be cleared before approval.", label: "Risks", count: ag.counts.risks, views: [["risks", "Risks found"], ["bank", "Clause bank check"], ["template", "Differences from our template"]] },
    { value: "g-comments", hint: "Reviewer comments and concerns, and whether each was fixed.", label: "Comments", count: ag.counts.unresolved_comments, views: [["openpoints", "Open points by clause"], ["resolution", "Were comments addressed?"], ["comments", "All comments"], ["objections", `Objections${ag.counts.open_objections ? ` (${ag.counts.open_objections})` : ""}`]] },
    { value: "g-changes", hint: "What changed between versions, and the signed-copy check.", label: "Changes", count: ag.counts.tracked_changes, views: [["changes", "Tracked changes"], ["versions", "All versions"], ["signed", "Signed copy check"]] },
    { value: "g-obligations", hint: "Things this contract requires someone to do, with due dates.", label: "Obligations", count: ag.counts.open_obligations, views: [["obligations", "Deliverables, payments & notices"]] },
    { value: "g-history", hint: "Who signed off, and everything that happened, with dates.", label: "History", views: [["approvals", "Approvals & sign-offs"], ["activity", "Activity log"]] },
  ];
  const group = groups.find((g) => g.views.some(([v]) => v === tab)) ?? groups[0];

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-slate-200/80 bg-white px-4 py-4 sm:px-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2"><h1 className="truncate font-display text-xl font-bold tracking-tight text-slate-900">{ag.title}</h1><RiskBadge level={ag.risk_level} score={ag.risk_score} /><StatusBadge status={ag.status} label={ag.status_label} />{ag.is_demo && <Badge tone="amber">Demo data</Badge>}{ag.is_archived && <Badge>Archived</Badge>}{ag.renewal?.state === "not_renewing" && <Badge tone="amber">Not renewing · ends {fmtDate(ag.expiry_date)}</Badge>}</div>
            <p className="mt-1 text-[0.78125rem] text-slate-500">{ag.agreement_code} · {ag.agreement_type} · {ag.counterparty} · {ag.department ?? "No department"} · Reviewer: {ag.assigned_reviewer?.full_name ?? "Unassigned"}{ag.owner && <> · Uploaded by: {ag.owner.full_name}</>}</p>
            {(ag.brands.length > 0 || ag.therapy_area || ag.plant) && <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
              {ag.brands.map((b) => <Badge key={b} tone="blue">{b}</Badge>)}
              {ag.therapy_area && <Badge>{ag.therapy_area}</Badge>}{ag.plant && <Badge>{ag.plant}</Badge>}
              <button className="text-[0.75rem] text-primary hover:underline" onClick={() => setTab("details")}>Edit</button></div>}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <WorkflowBar ag={ag} setTab={setTab} />
            {ag.capabilities.assign && <Button size="sm" variant="secondary" onClick={() => setAssign(true)}><UserPlus /> Assign</Button>}
            <Menu><MenuTrigger asChild><Button size="sm" variant="secondary">More <ChevronDown /></Button></MenuTrigger>
              <MenuContent>
                {ag.capabilities.upload && <MenuItem onSelect={() => nav(`/upload?agreement=${ag.id}`)}><Upload /> Upload revised version</MenuItem>}
                {ag.capabilities.upload && <MenuItem onSelect={() => nav(`/upload?agreement=${ag.id}&signed=1`)}><Upload /> Upload signed copy</MenuItem>}
                {ag.status === "approved" && ag.capabilities.transition && !ag.is_archived && <>
                  <MenuItem onSelect={() => setCycle("renewal")}><CalendarClock /> Start renewal</MenuItem>
                  <MenuItem onSelect={() => setCycle("amendment")}><FilePen /> Start amendment</MenuItem></>}
                {ag.versions.length > 1 && <MenuItem onSelect={() => nav(`/review/compare?agreement=${ag.id}`)}><GitCompare /> Compare versions</MenuItem>}
                <MenuItem onSelect={async () => { const r = await api.get<{ url: string }>(`/agreements/${ag.id}/versions/${vid}/download`); window.open(r.url, "_blank", "noopener"); }}><Download /> Download original</MenuItem>
                <MenuItem onSelect={() => downloadFile(`/reports/consolidated?agreement_id=${ag.id}&format=pdf`, "consolidated.pdf")}><FileBarChart /> Consolidated report (PDF)</MenuItem>
                <MenuItem onSelect={() => downloadFile(`/reports/consolidated?agreement_id=${ag.id}&format=xlsx`, "consolidated.xlsx")}><FileBarChart /> Consolidated report (Excel)</MenuItem>
                {ag.capabilities.reanalyze && <MenuItem onSelect={() => reanalyze.mutate(undefined)}><RefreshCw /> Re-run AI analysis</MenuItem>}
                {ag.capabilities.archive && <MenuItem onSelect={() => archive.mutate(undefined)}><Archive /> {ag.is_archived ? "Unarchive" : "Archive"}</MenuItem>}
                {ag.capabilities.delete && <><MenuSeparator /><MenuItem danger onSelect={() => setConfirmDel(true)}><Trash2 /> Delete</MenuItem></>}
              </MenuContent></Menu>
          </div>
        </div>
        {ag.cycle && <CycleBanner ag={ag} />}
        {ag.status === "approved" && ag.renewal?.state === "due" && (
          <div className="mt-3 flex flex-wrap items-center gap-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
            <CalendarClock className="h-4 w-4" /><span className="flex-1">The renewal of this contract must be decided by <b>{fmtDate(ag.renewal.decide_by)}</b>.{!ag.dates_verified && " The dates were read by the AI and still need to be checked."}</span>
            {!ag.dates_verified && ag.capabilities.transition && <Button size="sm" variant="secondary" onClick={() => setTab("overview")}>Check dates</Button>}
            {ag.capabilities.transition && <Button size="sm" onClick={() => setCycle("renewal")}>Start renewal</Button>}
          </div>)}
        {processing && job && (
          <div className="mt-3 flex items-center gap-3 rounded-md border border-blue-100 bg-primary-soft px-3 py-2 text-sm text-blue-900">
            <Loader2 className="h-4 w-4 animate-spin" /><span>Processing v{version?.version_number}: {titleCase(job.stage)}</span><Progress value={job.progress} className="max-w-xs" />
          </div>)}
        {job?.status === "failed" && (
          <div className="mt-3 flex flex-wrap items-center gap-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
            <AlertTriangle className="h-4 w-4" /><span className="flex-1">Processing failed: {job.error}</span>
            <Button size="sm" variant="secondary" loading={retry.isPending} onClick={() => retry.mutate(undefined)}><RefreshCw /> Retry</Button>
          </div>)}
      </div>

      <div className="flex min-h-0 flex-1">
        {left && (
          <aside className="hidden w-64 shrink-0 flex-col border-r bg-white md:flex">
            <div className="space-y-2 border-b p-3">
              <Select aria-label="Version" value={vid} onChange={(e) => { setVersionId(e.target.value); setFocus([]); }}>
                {[...ag.versions].reverse().map((v) => <option key={v.id} value={v.id}>v{v.version_number} — {v.label}{v.is_signed_copy && v.label !== "Signed copy" ? " (signed)" : ""}{v.id === ag.current_version_id ? " (current)" : ""}</option>)}
              </Select>
              <div className="relative"><Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                <Input value={search} onChange={(e) => { setSearch(e.target.value); if (tab !== "viewer") setTab("viewer"); }} placeholder="Search in document" className="h-8 pl-8 text-[0.8125rem]" aria-label="Search in document" /></div>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto p-2">
              <p className="px-2 py-1 text-[0.6875rem] font-semibold uppercase text-slate-400">Outline & clauses</p>
              {content.data?.clauses.map((c) => (
                <button key={c.id} onClick={() => locate(c.paragraph_ids)} className={cn("block w-full truncate rounded px-2 py-1.5 text-left text-[0.8125rem] hover:bg-slate-100", focus[0] === c.paragraph_ids[0] && "bg-primary-soft text-primary")}>
                  <span className="text-slate-400">{c.clause_ref !== "preamble" && !c.clause_ref.startsWith("S") ? `${c.clause_ref}.` : "§"}</span> {c.title}</button>))}
              {content.data?.content?.page_count && <>
                <p className="mt-3 px-2 py-1 text-[0.6875rem] font-semibold uppercase text-slate-400">Pages</p>
                <div className="flex flex-wrap gap-1 px-2">{Array.from({ length: content.data.content.page_count }).map((_, i) => (
                  <button key={i} className="rounded border px-2 py-0.5 text-xs hover:border-primary" onClick={() => { setTab("viewer"); setTimeout(() => (document.getElementById(`page-${i + 1}`) ?? document.getElementById(`pdf-page-${i + 1}`))?.scrollIntoView({ behavior: "smooth" }), 100); }}>{i + 1}</button>))}</div></>}
            </div>
          </aside>)}

        <section className="flex min-w-0 flex-1 flex-col">
          <div className="flex items-center border-b bg-white">
            <Button variant="ghost" size="iconSm" className="mx-1 hidden md:inline-flex" aria-label="Toggle outline" onClick={() => setLeft((l) => !l)}><PanelLeft /></Button>
            <Tabs value={group.value} onValueChange={(g) => setTab(groups.find((x) => x.value === g)!.views[0][0])}
              tabs={groups.map(({ value, label, count }) => ({ value, label, count: count || undefined }))} className="min-w-0 flex-1 [&>div]:flex-wrap [&>div]:gap-0 [&>div]:border-0 [&_button]:px-2.5"><span /></Tabs>
            <Button variant="ghost" size="iconSm" className="mx-1 hidden xl:inline-flex" aria-label="Toggle insights" onClick={() => setRight((r) => !r)}><PanelRight /></Button>
          </div>
          <div className="flex gap-1 border-b bg-slate-50/70 px-3 py-1.5" role="group" aria-label={`${group.label} views`}>
            {group.views.map(([v, label]) => (
              <button key={v} onClick={() => setTab(v)} aria-pressed={tab === v}
                className={cn("whitespace-nowrap rounded-md px-2.5 py-1 text-[0.78125rem] font-medium", tab === v ? "bg-white text-primary shadow-sm ring-1 ring-slate-200" : "text-slate-500 hover:text-slate-800")}>
                {label}</button>))}
            {group.hint && <span className="ml-auto hidden self-center truncate pl-3 text-[0.75rem] text-slate-500 2xl:block">{group.hint}</span>}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {!vid ? <EmptyState title="No document version" /> : (
              <Tabs value={tab} onValueChange={setTab} tabs={[]} className="h-full [&>div:first-child]:hidden">
                <TabPanel value="overview"><OverviewTab ag={ag} versionId={vid} onLocate={locate} clauseMap={clauseMap} /></TabPanel>
                <TabPanel value="viewer" className="h-full"><DocumentViewer versionId={vid} focusIds={focus} canComment={ag.capabilities.comment} search={search} /></TabPanel>
                <TabPanel value="summary"><SummaryTab versionId={vid} canRegenerate={ag.capabilities.reanalyze} /></TabPanel>
                <TabPanel value="clauses"><ClausesTab versionId={vid} onLocate={locate} /></TabPanel>
                <TabPanel value="risks"><RisksTab versionId={vid} canVerify={ag.capabilities.verify} onLocate={locate} /></TabPanel>
                <TabPanel value="openpoints"><OpenPointsTab agreementId={ag.id} versionId={vid} clauseMap={clauseMap} onLocate={locate} /></TabPanel>
                <TabPanel value="comments"><CommentsTab versionId={vid} onLocate={locate} canComment={ag.capabilities.comment} /></TabPanel>
                <TabPanel value="objections" className="p-4"><ObjectionList agreementId={ag.id} /></TabPanel>
                <TabPanel value="obligations" className="p-4"><ObligationList agreement={ag} /></TabPanel>
                <TabPanel value="resolution" className="p-4"><ResolutionTable agreementId={ag.id} versionId={vid} canOverride={ag.capabilities.override} onLocate={locate} /></TabPanel>
                <TabPanel value="changes"><TrackChangesTab versionId={vid} onLocate={locate} /></TabPanel>
                <TabPanel value="versions"><VersionsTab ag={ag} selected={vid} onSelect={(v) => { setVersionId(v); setTab("viewer"); }} /></TabPanel>
                <TabPanel value="template"><TemplateTab versionId={vid} /></TabPanel>
                <TabPanel value="approvals"><ApprovalsTab agreementId={ag.id} /></TabPanel>
                <TabPanel value="activity"><ActivityTab agreementId={ag.id} /></TabPanel>
                <TabPanel value="details"><DetailsTab ag={ag} /></TabPanel>
                <TabPanel value="related"><RelatedTab ag={ag} /></TabPanel>
                <TabPanel value="signed"><SignedCheckTab ag={ag} /></TabPanel>
                <TabPanel value="bank"><ClauseBankCheckTab agreementId={ag.id} versionId={vid} onLocate={locate} /></TabPanel>
              </Tabs>)}
          </div>
        </section>

        {right && vid && <aside className="hidden w-72 shrink-0 overflow-y-auto border-l bg-white xl:block 2xl:w-80"><RightPanel ag={ag} versionId={vid} onLocate={locate} setTab={setTab} /></aside>}
      </div>
      {cycle && <StartCycleDialog agreementId={ag.id} title={ag.title} reason={cycle} onClose={() => setCycle(null)} />}
      <AssignDialog ag={ag} open={assign} onOpenChange={setAssign} />
      <ConfirmDialog open={confirmDel} onOpenChange={setConfirmDel} danger title="Delete agreement permanently?" confirmLabel="Delete" loading={del.isPending}
        message="All versions, stored originals and review history will be removed. This cannot be undone." onConfirm={() => del.mutate(undefined)} />
    </div>
  );
}
