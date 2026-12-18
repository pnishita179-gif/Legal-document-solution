/** Objections, obligations and renewal/amendment reviews. Used by the Tracker pages (all contracts) and by one contract's page. */
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlarmClock, ArrowRight, CalendarClock, CheckCircle2, CircleCheckBig, Clock, FileText, ListChecks, MessageSquareWarning, Pencil, Plus, Reply, RotateCcw, Sparkles, UserX, X } from "lucide-react";
import { Badge, Button, Card, ConfirmDialog, Dialog, EmptyState, ErrorState, Field, Input, Select, Skeleton, Textarea } from "@/components/ui";
import { FilterChip, SearchBox, Segmented } from "@/components/common/FilterChip";
import { api } from "@/services/api";
import { useAction, useUsers } from "@/hooks";
import { useAuth } from "@/services/auth";
import type { AgreementDetail, AgreementRef, Cycle, ObjectionItem, ObligationItem } from "@/types";
import { cn, fmtDate, relTime } from "@/utils/format";

type Tone = "neutral" | "blue" | "green" | "amber" | "red" | "purple";
/** Everything that can change when an objection, obligation or review cycle changes. */
export const TRACKING_KEYS = ["objections", "obligations", "renewals", "tracker-comments", "cycles", "agreement", "agreements", "comments", "approvals", "approval-chain", "assignments", "dashboard", "calendar"].map((k) => [k]);

// ---------------------------------------------------------------- shared page parts
const STAT_TONE = {
  slate: "bg-slate-100 text-slate-600", blue: "bg-blue-50 text-blue-600", amber: "bg-amber-50 text-amber-600",
  red: "bg-red-50 text-red-600", green: "bg-emerald-50 text-emerald-600", purple: "bg-purple-50 text-purple-600",
} as const;
export type Stat = { label: string; value: number; icon: ReactNode; tone: keyof typeof STAT_TONE; hint?: string };

/** A row of four small summary tiles at the top of a Tracker page. */
export function StatStrip({ items, loading }: { items: Stat[]; loading?: boolean }) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {items.map((t) => (
        <div key={t.label} className="flex items-center gap-3.5 rounded-2xl border border-slate-200/80 bg-white px-4 py-3.5 shadow-card">
          <span className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-xl [&_svg]:h-5 [&_svg]:w-5", STAT_TONE[t.tone])}>{t.icon}</span>
          <div className="min-w-0">
            {loading ? <Skeleton className="mb-1 h-6 w-10" /> : <p className="font-display text-2xl font-extrabold leading-none tabular-nums text-slate-900">{t.value}</p>}
            <p className="mt-1 truncate text-sm font-medium text-slate-700">{t.label}</p>
            {t.hint && <p className="truncate text-xs text-slate-500">{t.hint}</p>}
          </div>
        </div>
      ))}
    </div>
  );
}

/** The white filter bar that sits between the summary tiles and the list. */
export function FilterBar({ children, plain }: { children: ReactNode; plain?: boolean }) {
  return <div className={cn("flex flex-wrap items-center gap-2", !plain && "rounded-2xl border border-slate-200/80 bg-white p-2.5 shadow-card")}>{children}</div>;
}

/** Items grouped by their contract, in the order the contracts first appear. */
type Ref = Omit<AgreementRef, "counterparty"> & { counterparty?: string };
export function byContract<T extends { agreement: Ref }>(rows: T[]) {
  const m = new Map<string, { a: T["agreement"]; items: T[] }>();
  for (const r of rows) {
    if (!m.has(r.agreement.id)) m.set(r.agreement.id, { a: r.agreement, items: [] });
    m.get(r.agreement.id)!.items.push(r);
  }
  return [...m.values()];
}

const plural = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

/** The heading of one contract's block: name, code and company once, then a count and a link. */
export function ContractHead({ a, tab, count, noun, sub }: { a: Ref; tab: string; count: number; noun: string; sub?: boolean }) {
  const nav = useNavigate();
  return (
    <div className={cn("flex items-center gap-3 border-b border-slate-200 px-5", sub ? "bg-slate-50/80 py-2.5" : "bg-slate-50 py-3")}>
      <span className={cn("flex shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary", sub ? "h-7 w-7 [&_svg]:h-4 [&_svg]:w-4" : "h-9 w-9 [&_svg]:h-[18px] [&_svg]:w-[18px]")}><FileText /></span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold text-slate-900">{a.title}</p>
        <p className="truncate text-xs text-slate-500">{a.agreement_code}{a.counterparty && ` · ${a.counterparty}`}</p>
      </div>
      <span className="shrink-0 rounded-full bg-white px-2.5 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-slate-200">{plural(count, noun)}</span>
      <Button size="sm" variant="ghost" className="shrink-0" onClick={() => nav(`/agreements/${a.id}?tab=${tab}`)}>Open contract <ArrowRight /></Button>
    </div>
  );
}

/** One card per contract, holding that contract's items as rows. */
export function ContractGroup({ a, tab, count, noun, children }: { a: Ref; tab: string; count: number; noun: string; children: ReactNode }) {
  return <Card className="overflow-hidden"><ContractHead a={a} tab={tab} count={count} noun={noun} /><div className="divide-y divide-slate-200">{children}</div></Card>;
}

function ContractLink({ a, tab }: { a: AgreementRef; tab: string }) {
  const nav = useNavigate();
  return <button onClick={() => nav(`/agreements/${a.id}?tab=${tab}`)} className="truncate text-left text-[0.8125rem] font-medium text-primary hover:underline">{a.title} <span className="font-normal text-slate-400">{a.agreement_code}</span></button>;
}

// ---------------------------------------------------------------- objections
export const OBJECTION: Record<ObjectionItem["status"], { label: string; tone: Tone }> = {
  open: { label: "Open", tone: "amber" }, accepted: { label: "Accepted", tone: "green" }, overruled: { label: "Overruled", tone: "red" }, withdrawn: { label: "Withdrawn", tone: "neutral" },
};
const ACCENT: Record<ObjectionItem["status"], string> = { open: "border-l-amber-400", accepted: "border-l-emerald-400", overruled: "border-l-red-400", withdrawn: "border-l-slate-300" };
const SOURCE: Record<ObjectionItem["source"], string> = { app: "Raised in the app", word: "Word comment", signoff: "Asked for changes at sign-off" };
type Decision = "accept" | "overrule" | "withdraw" | "reopen";
const DECISION: Record<Decision, { title: string; label: string; help: string; placeholder: string; done: string }> = {
  accept: { title: "Accept this objection", label: "Accept", help: "Legal agrees. Say what was or will be changed in the contract.", placeholder: "e.g. Payment term changed to 45 days in clause 3", done: "Objection accepted" },
  overrule: { title: "Overrule this objection", label: "Overrule", help: "The contract stays as it is. The person who raised this will see your reason.", placeholder: "Why the contract can go ahead as it is", done: "Objection overruled" },
  withdraw: { title: "Withdraw your objection", label: "Withdraw", help: "You no longer object. It stays in the record as withdrawn.", placeholder: "Optional", done: "Objection withdrawn" },
  reopen: { title: "Reopen this objection", label: "Reopen", help: "It will block approval again until Legal decides.", placeholder: "Why this needs another look", done: "Objection reopened" },
};

function ObjectionCard({ o, showContract, bare }: { o: ObjectionItem; showContract: boolean; bare?: boolean }) {
  const { can } = useAuth();
  const { data: users } = useUsers();
  const [decision, setDecision] = useState<Decision | null>(null);
  const [note, setNote] = useState("");
  const [reply, setReply] = useState<string | null>(null);
  const decide = useAction(() => api.post(`/objections/${o.id}/decision`, { action: decision, note }), { success: () => DECISION[decision!].done, invalidate: TRACKING_KEYS, onSuccess: () => { setDecision(null); setNote(""); } });
  const send = useAction(() => api.post(`/objections/${o.id}/replies`, { text: reply }), { success: "Reply posted", invalidate: [["objections"]], onSuccess: () => setReply(null) });
  const assign = useAction((id: string) => api.patch(`/objections/${o.id}`, { owner_id: id }), { success: "Owner changed", invalidate: [["objections"]] });
  const open = o.status === "open";
  const legal = (users ?? []).filter((u) => u.roles.some((r) => r === "Legal Reviewer" || r === "Legal Admin"));
  return (
    <div data-testid="objection" className={cn("overflow-hidden border-l-4", !bare && "rounded-2xl border border-slate-200/80 bg-white shadow-card", ACCENT[o.status])}><div className="space-y-2.5 px-5 pb-3 pt-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={OBJECTION[o.status].tone}>{OBJECTION[o.status].label}</Badge>
        {o.clause_ref && <Badge>Clause {o.clause_ref}</Badge>}
        {showContract && <ContractLink a={o.agreement} tab="objections" />}
        {open && <span className={cn("ml-auto text-xs", o.days_open > 7 ? "font-semibold text-risk-high" : "text-slate-500")}>{o.days_open === 0 ? "Raised today" : `Open for ${o.days_open} day${o.days_open === 1 ? "" : "s"}`}</span>}
      </div>
      <p className="text-sm text-slate-900">{o.text}</p>
      <p className="text-xs text-slate-500">{o.raised_by}{o.department && ` · ${o.department}`} · {fmtDate(o.raised_at)} · {SOURCE[o.source]}{o.step_name && ` (${o.step_name})`}</p>
      {o.discussion.length > 0 && <ul className="ml-1 space-y-1.5 border-l-2 border-slate-200 pl-3">{o.discussion.map((d, i) => (
        <li key={i} className="text-[0.8125rem]"><b>{d.author}</b> <span className="text-xs text-slate-400">{relTime(d.at)}</span><p className="text-slate-700">{d.text}</p></li>))}</ul>}
      {!open && (o.decided_by || o.decision_note) && <p className="rounded-md bg-slate-50 px-3 py-2 text-[0.8125rem] text-slate-700"><b>{OBJECTION[o.status].label}</b> by {o.decided_by} on {fmtDate(o.decided_at)}{o.decision_note && <>: {o.decision_note}</>}</p>}
    </div>
      <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 bg-slate-50/70 px-5 py-2.5">
        {open && o.can_decide && <><Button size="sm" variant="secondary" onClick={() => setDecision("accept")}>Accept</Button><Button size="sm" variant="secondary" onClick={() => setDecision("overrule")}>Overrule</Button></>}
        {open && o.can_withdraw && <Button size="sm" variant="secondary" onClick={() => setDecision("withdraw")}>Withdraw</Button>}
        {open && o.can_discuss && reply === null && <Button size="sm" variant="ghost" onClick={() => setReply("")}><Reply /> Reply</Button>}
        {!open && (o.can_decide || o.can_withdraw) && <Button size="sm" variant="ghost" onClick={() => setDecision("reopen")}><RotateCcw /> Reopen</Button>}
        {open && (can("reviews.verify") ? (
          <label className="ml-auto flex items-center gap-2 text-xs text-slate-500">To be answered by
            <Select aria-label="Who answers this objection" className="h-8 w-48 text-[0.8125rem]" value={o.owner?.id ?? ""} disabled={assign.isPending} onChange={(e) => assign.mutate(e.target.value)}>
              {!o.owner && <option value="">Not assigned</option>}
              {o.owner && !legal.some((u) => u.id === o.owner!.id) && <option value={o.owner.id}>{o.owner.full_name}</option>}
              {legal.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select></label>
        ) : o.owner && <span className="ml-auto text-xs text-slate-500">To be answered by {o.owner.full_name}</span>)}
      </div>
      {reply !== null && <div className="flex gap-2 border-t border-slate-100 px-5 py-3"><Input autoFocus value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Write a reply" />
        <Button size="sm" disabled={!reply.trim()} loading={send.isPending} onClick={() => send.mutate(undefined)}>Reply</Button><Button size="sm" variant="ghost" onClick={() => setReply(null)}>Cancel</Button></div>}
      {decision && <Dialog open onOpenChange={(x) => { if (!x) { setDecision(null); setNote(""); } }} title={DECISION[decision].title} description={DECISION[decision].help}
        footer={<><Button variant="secondary" onClick={() => { setDecision(null); setNote(""); }}>Cancel</Button>
          <Button loading={decide.isPending} disabled={decision !== "withdraw" && note.trim().length < 5} onClick={() => decide.mutate(undefined)}>{DECISION[decision].label}</Button></>}>
        <blockquote className="mb-3 border-l-2 border-slate-300 pl-3 text-sm text-slate-600">{o.text}</blockquote>
        <Field label="Reason" required={decision !== "withdraw"}><Textarea autoFocus value={note} onChange={(e) => setNote(e.target.value)} placeholder={DECISION[decision].placeholder} /></Field>
      </Dialog>}
    </div>
  );
}

export function ObjectionList({ agreementId }: { agreementId?: string }) {
  const [show, setShow] = useState<"open" | "all">("open");
  const [search, setSearch] = useState("");
  const [dept, setDept] = useState("");
  const q = useQuery({ queryKey: ["objections", agreementId ?? "all"], queryFn: () => api.get<ObjectionItem[]>(`/objections${agreementId ? `?agreement_id=${agreementId}` : ""}`) });
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const all = q.data ?? [];
  const s = search.toLowerCase();
  const rows = all.filter((o) => (show === "all" || o.status === "open") && (!dept || o.department === dept)
    && (!s || `${o.text} ${o.raised_by} ${o.agreement.title} ${o.agreement.agreement_code} ${o.agreement.counterparty}`.toLowerCase().includes(s)));
  const depts = [...new Set(all.map((o) => o.department).filter(Boolean))] as string[];
  const openOnes = all.filter((o) => o.status === "open");
  return (
    <div className="space-y-4">
      {!agreementId && <StatStrip loading={q.isLoading} items={[
        { label: "Open", value: openOnes.length, icon: <MessageSquareWarning />, tone: "amber", hint: "Blocking approval" },
        { label: "Waiting over a week", value: openOnes.filter((o) => o.days_open > 7).length, icon: <Clock />, tone: "red", hint: "Open more than 7 days" },
        { label: "Not assigned", value: openOnes.filter((o) => !o.owner).length, icon: <UserX />, tone: "slate", hint: "Nobody to answer yet" },
        { label: "Decided", value: all.length - openOnes.length, icon: <CircleCheckBig />, tone: "green", hint: "Accepted, overruled or withdrawn" },
      ]} />}
      <FilterBar plain={!!agreementId}>
        <Segmented label="Objections shown" value={show} onChange={setShow} options={[["open", `Open (${all.filter((o) => o.status === "open").length})`], ["all", `All (${all.length})`]]} />
        {!agreementId && <SearchBox className="w-64" value={search} onChange={setSearch} placeholder="Search objections or contracts" />}
        {depts.length > 1 && <FilterChip label="Department" value={dept} onChange={setDept} options={depts.map((d) => ({ value: d, label: d }))} />}
      </FilterBar>
      {q.isLoading ? <Skeleton className="h-40" /> : rows.length === 0
        ? <Card><EmptyState icon={<MessageSquareWarning className="h-6 w-6" />} title={show === "open" && all.length ? "No open objections" : "No objections"}
            description="To raise one, open the contract, hover over a paragraph, click the comment icon and tick “This is an objection”." /></Card>
        : agreementId ? rows.map((o) => <ObjectionCard key={o.id} o={o} showContract={false} />)
        : byContract(rows).map((g) => <ContractGroup key={g.a.id} a={g.a} tab="objections" count={g.items.length} noun="objection">
            {g.items.map((o) => <ObjectionCard key={o.id} o={o} showContract={false} bare />)}</ContractGroup>)}
    </div>
  );
}

// ---------------------------------------------------------------- obligations
const KINDS: Record<ObligationItem["kind"], string> = { obligation: "Obligation", deliverable: "Deliverable", payment: "Payment", report: "Report", notice: "Notice" };
const REPEATS: Record<ObligationItem["recurrence"], string> = { none: "Does not repeat", monthly: "Every month", quarterly: "Every 3 months", half_yearly: "Every 6 months", yearly: "Every year" };
type Form = { title: string; kind: string; party: string; owner_id: string; due_date: string; recurrence: string; clause_ref: string; note: string };

function ObligationDialog({ agreementId, o, onClose }: { agreementId: string; o: ObligationItem | null; onClose: () => void }) {
  const { user } = useAuth();
  const { data: users } = useUsers();
  const suggested = o?.status === "suggested";
  const [f, setF] = useState<Form>({ title: o?.title ?? "", kind: o?.kind ?? "obligation", party: o?.party ?? "us", owner_id: o?.owner?.id ?? (o ? "" : user?.id ?? ""), due_date: o?.due_date ?? "", recurrence: o?.recurrence ?? "none", clause_ref: o?.clause_ref ?? "", note: o?.note ?? "" });
  const set = (k: keyof Form) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const save = useAction(() => {
    const { clause_ref, ...rest } = f;
    const body = { ...rest, due_date: f.due_date || null };
    return o ? api.patch(`/obligations/${o.id}`, { ...body, ...(suggested ? { status: "open" } : {}) }) : api.post(`/agreements/${agreementId}/obligations`, { ...body, clause_ref: clause_ref.trim() || null });
  }, { success: o && !suggested ? "Saved" : "Now tracked. The owner has been told.", invalidate: TRACKING_KEYS, onSuccess: onClose });
  const needsDate = f.recurrence !== "none" && !f.due_date;
  return (
    <Dialog open onOpenChange={(x) => !x && onClose()} size="lg" title={suggested ? "Confirm obligation" : o ? "Edit obligation" : "Add obligation"}
      description={suggested ? "Check this against the clause, then choose who is responsible and when it is due." : undefined}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={save.isPending} disabled={f.title.trim().length < 3 || !f.owner_id || needsDate} onClick={() => save.mutate(undefined)}>{suggested ? "Confirm & track" : "Save"}</Button></>}>
      {o?.source_text && <blockquote className="mb-4 rounded-md border-l-4 border-primary/40 bg-slate-50 px-3 py-2 text-[0.8125rem] text-slate-700"><b>Clause {o.clause_ref}:</b> “{o.source_text}”</blockquote>}
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="sm:col-span-2"><Field label="What must be done" required><Input value={f.title} onChange={set("title")} placeholder="e.g. Send the quarterly stock report" /></Field></div>
        <Field label="Type"><Select value={f.kind} onChange={set("kind")}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Who must do it"><Select value={f.party} onChange={set("party")}><option value="us">Our company</option><option value="counterparty">The other party</option></Select></Field>
        <Field label="Owner" required hint={f.party === "counterparty" ? "The person here who checks that the other party does it" : "Gets the reminders and marks it done"}>
          <Select value={f.owner_id} onChange={set("owner_id")}><option value="">Select…</option>{users?.filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.full_name}{u.department ? ` · ${u.department}` : ""}</option>)}</Select></Field>
        <Field label="Due date" required={f.recurrence !== "none"} hint={needsDate ? "A repeating obligation needs its first due date" : f.due_date ? undefined : "Without a date there are no reminders"}><Input type="date" value={f.due_date} onChange={set("due_date")} /></Field>
        <Field label="Repeats"><Select value={f.recurrence} onChange={set("recurrence")}>{Object.entries(REPEATS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        {!o && <Field label="Clause number"><Input value={f.clause_ref} onChange={set("clause_ref")} placeholder="e.g. 3" maxLength={40} /></Field>}
        <div className="sm:col-span-2"><Field label="Note"><Textarea value={f.note} onChange={set("note")} /></Field></div>
      </div>
    </Dialog>
  );
}

function Due({ o }: { o: ObligationItem }) {
  if (!o.due_date) return <span className="text-xs text-slate-400">No date</span>;
  const d = o.days_left ?? 0;
  return <div className="text-right"><p className="text-sm font-medium tabular-nums text-slate-900">{fmtDate(o.due_date)}</p>
    {o.status === "open" && <p className={cn("text-xs", o.overdue ? "font-semibold text-risk-high" : d <= 7 ? "font-medium text-amber-700" : "text-slate-500")}>{o.overdue ? `${-d} day${d === -1 ? "" : "s"} overdue` : d === 0 ? "Due today" : `In ${d} day${d === 1 ? "" : "s"}`}</p>}</div>;
}

function ObligationRow({ o, showContract, onEdit }: { o: ObligationItem; showContract: boolean; onEdit: () => void }) {
  const [finish, setFinish] = useState(false);
  const [note, setNote] = useState("");
  const patch = useAction((status: string) => api.patch(`/obligations/${o.id}`, { status }), { success: "Updated", invalidate: TRACKING_KEYS });
  const done = useAction(() => api.post<ObligationItem>(`/obligations/${o.id}/complete`, { note }), {
    success: (r) => (r.status === "open" ? `Done. Next one is due ${fmtDate(r.due_date)}.` : "Marked as done"), invalidate: TRACKING_KEYS, onSuccess: () => { setFinish(false); setNote(""); } });
  return (
    <li data-testid="obligation" className="flex flex-wrap items-start gap-x-4 gap-y-2 px-5 py-3.5">
      <div className="min-w-[16rem] flex-1 space-y-1">
        <p className={cn("text-sm font-medium text-slate-900", o.status === "done" && "text-slate-500 line-through")}>{o.title}</p>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge>{KINDS[o.kind]}</Badge><Badge tone={o.party === "us" ? "blue" : "purple"}>{o.party === "us" ? "Our company" : "Other party"}</Badge>
          {o.clause_ref && <Badge>Clause {o.clause_ref}</Badge>}{o.recurrence !== "none" && <Badge>{REPEATS[o.recurrence]}</Badge>}
          {showContract && <ContractLink a={o.agreement} tab="obligations" />}</div>
        {o.status === "suggested" && o.source_text && <p className="text-[0.8125rem] text-slate-600">“{o.source_text}”</p>}
        {o.note && <p className="text-[0.8125rem] text-slate-600">{o.note}</p>}
        <p className="text-xs text-slate-500">{o.owner ? `Owner: ${o.owner.full_name}` : "No owner yet"}{o.last_done_at && ` · Last done ${fmtDate(o.last_done_at)} by ${o.last_done_by}`}</p>
      </div>
      <Due o={o} />
      <div className="flex items-center gap-1">
        {o.status === "suggested" && o.can_manage && <><Button size="sm" onClick={onEdit}>Confirm</Button><Button size="sm" variant="ghost" disabled={patch.isPending} onClick={() => patch.mutate("dismissed")}><X /> Not needed</Button></>}
        {o.status === "open" && o.can_complete && <Button size="sm" variant="secondary" onClick={() => setFinish(true)}><CheckCircle2 /> Mark done</Button>}
        {o.status === "open" && o.can_manage && <><Button size="iconSm" variant="ghost" aria-label={`Edit ${o.title}`} onClick={onEdit}><Pencil /></Button>
          <Button size="iconSm" variant="ghost" aria-label={`Stop tracking ${o.title}`} title="Stop tracking" disabled={patch.isPending} onClick={() => patch.mutate("dismissed")}><X /></Button></>}
        {(o.status === "done" || o.status === "dismissed") && o.can_manage && (o.owner ? <Button size="sm" variant="ghost" disabled={patch.isPending} onClick={() => patch.mutate("open")}><RotateCcw /> Reopen</Button> : <Badge>Not needed</Badge>)}
      </div>
      <Dialog open={finish} onOpenChange={setFinish} title="Mark as done" description={o.recurrence !== "none" ? "The next one will be created automatically." : undefined}
        footer={<><Button variant="secondary" onClick={() => setFinish(false)}>Cancel</Button><Button loading={done.isPending} onClick={() => done.mutate(undefined)}>Mark done</Button></>}>
        <p className="mb-3 text-sm text-slate-700">{o.title}</p>
        <Field label="Note" hint="Optional, e.g. the invoice or report number"><Input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      </Dialog>
    </li>
  );
}

export function ObligationList({ agreement }: { agreement?: AgreementDetail }) {
  const [mine, setMine] = useState<"all" | "mine">("all");
  const [status, setStatus] = useState<"live" | "closed">("live");
  const [search, setSearch] = useState("");
  const [edit, setEdit] = useState<{ agreementId: string; o: ObligationItem | null } | null>(null);
  const [clear, setClear] = useState(false);
  const id = agreement?.id;
  const inForce = !agreement || agreement.status === "approved" || !!agreement.cycle;
  const manage = !!agreement && agreement.capabilities.obligations && inForce;
  const q = useQuery({ queryKey: ["obligations", id ?? "all", mine], queryFn: () => api.get<ObligationItem[]>(`/obligations?mine=${mine === "mine"}${id ? `&agreement_id=${id}` : ""}`) });
  const suggest = useAction(() => api.post<{ added: number }>(`/agreements/${id}/obligations/suggest`), { success: (r) => (r.added ? `${r.added} suggestion${r.added === 1 ? "" : "s"} found. Please check each one.` : "Nothing new found in this contract"), invalidate: [["obligations"], ["agreement"]] });
  const dismissAll = useAction(() => api.post(`/agreements/${id}/obligations/dismiss-suggestions`), { success: "Suggestions cleared", invalidate: [["obligations"], ["agreement"]], onSuccess: () => setClear(false) });
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  if (!inForce) return <Card><EmptyState icon={<ListChecks className="h-6 w-6" />} title="Nothing to track yet" description="Once this contract is approved, its deliverables, payments, reports and notices are tracked here with an owner and a due date." /></Card>;
  const s = search.toLowerCase();
  const rows = (q.data ?? []).filter((o) => !s || `${o.title} ${o.owner?.full_name ?? ""} ${o.agreement.title} ${o.agreement.agreement_code} ${o.agreement.counterparty}`.toLowerCase().includes(s));
  const group = (st: string[]) => rows.filter((o) => st.includes(o.status));
  const list = (title: string, items: ObligationItem[], hint?: string, action?: React.ReactNode) => items.length > 0 && (
    <Card className="overflow-hidden"><div className="flex items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5"><div><p className="text-[0.9375rem] font-semibold text-slate-900">{title} ({items.length})</p>{hint && <p className="text-xs text-slate-500">{hint}</p>}</div>{action}</div>
      {agreement ? <ul className="divide-y divide-slate-100">{items.map(row)}</ul>
        : byContract(items).map((g) => <Fragment key={g.a.id}><ContractHead sub a={g.a} tab="obligations" count={g.items.length} noun="item" />
            <ul className="divide-y divide-slate-100 border-b border-slate-200 last:border-b-0 [&>li]:pl-[3.75rem]">{g.items.map(row)}</ul></Fragment>)}</Card>);
  const row = (o: ObligationItem) => <ObligationRow key={o.id} o={o} showContract={false} onEdit={() => setEdit({ agreementId: o.agreement.id, o })} />;
  const live = group(["open"]), sugg = group(["suggested"]), closed = group(["done", "dismissed"]);
  const empty = status === "live" ? !live.length && !sugg.length : !closed.length;
  const all = q.data ?? [];
  const openAll = all.filter((o) => o.status === "open");
  return (
    <div className="space-y-4">
      {!agreement && <StatStrip loading={q.isLoading} items={[
        { label: "To confirm", value: all.filter((o) => o.status === "suggested").length, icon: <Sparkles />, tone: "purple", hint: "Found by the AI" },
        { label: "To do", value: openAll.length, icon: <ListChecks />, tone: "blue", hint: "Being tracked" },
        { label: "Overdue", value: openAll.filter((o) => o.overdue).length, icon: <AlarmClock />, tone: "red", hint: "Past the due date" },
        { label: "Due this week", value: openAll.filter((o) => !o.overdue && o.days_left !== null && o.days_left <= 7).length, icon: <CalendarClock />, tone: "amber", hint: "In the next 7 days" },
      ]} />}
      <FilterBar plain={!!agreement}>
        <Segmented label="Whose obligations" value={mine} onChange={setMine} options={[["all", "All"], ["mine", "Mine"]]} />
        <Segmented label="Obligations shown" value={status} onChange={setStatus} options={[["live", "To do"], ["closed", "Finished"]]} />
        {!agreement && <SearchBox className="w-64" value={search} onChange={setSearch} placeholder="Search obligations or contracts" />}
        {manage && <div className="ml-auto flex gap-2"><Button size="sm" variant="secondary" loading={suggest.isPending} onClick={() => suggest.mutate(undefined)}><Sparkles /> Find in contract</Button>
          <Button size="sm" onClick={() => setEdit({ agreementId: id!, o: null })}><Plus /> Add</Button></div>}
      </FilterBar>
      {q.isLoading ? <Skeleton className="h-40" /> : empty
        ? <Card><EmptyState icon={<ListChecks className="h-6 w-6" />} title={status === "live" ? "Nothing to do" : "Nothing finished yet"}
            description={manage ? "Use “Find in contract” to get suggestions from the clauses, or add one yourself." : "Obligations are added on each approved contract, under its Obligations tab."} /></Card>
        : status === "live" ? <>
          {list("Suggested from the contract", sugg, "Read by the AI. Nothing is tracked until a person confirms it.", manage && sugg.length > 1 ? <Button size="sm" variant="ghost" onClick={() => setClear(true)}>Clear all</Button> : undefined)}
          {list("To do", live)}</> : list("Finished or not needed", closed)}
      {edit && <ObligationDialog agreementId={edit.agreementId} o={edit.o} onClose={() => setEdit(null)} />}
      <ConfirmDialog open={clear} onOpenChange={setClear} title="Clear all suggestions?" confirmLabel="Clear" loading={dismissAll.isPending} message="The suggestions that nobody has confirmed will be marked as not needed." onConfirm={() => dismissAll.mutate(undefined)} />
    </div>
  );
}

// ---------------------------------------------------------------- renewal / amendment review
export const REASON = { renewal: "Renewal", amendment: "Amendment" } as const;

export function StartCycleDialog({ agreementId, title, reason, onClose }: { agreementId: string; title?: string; reason: "renewal" | "amendment"; onClose: () => void }) {
  const [note, setNote] = useState("");
  const start = useAction(() => api.post(`/agreements/${agreementId}/cycle`, { reason, note }), { success: `${REASON[reason]} review started`, invalidate: TRACKING_KEYS, onSuccess: onClose });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`Start ${reason} review`} description={title}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={start.isPending} onClick={() => start.mutate(undefined)}>Start review</Button></>}>
      <p className="mb-3 text-sm text-slate-600">The contract goes back through review and approval. The approved version stays in force until the new one is approved.</p>
      <Field label={reason === "renewal" ? "What should be reviewed" : "What needs to change"}><Textarea autoFocus value={note} onChange={(e) => setNote(e.target.value)} placeholder="Optional. The reviewer will see this." /></Field>
    </Dialog>
  );
}

/** Shown on a contract that is back in review, with the steps that only apply to a renewal or amendment. */
export function CycleBanner({ ag }: { ag: AgreementDetail }) {
  const c = ag.cycle as Cycle;
  const [date, setDate] = useState(c.new_expiry_date ?? "");
  const [end, setEnd] = useState<"not_renewed" | "withdrawn" | null>(null);
  useEffect(() => setDate(c.new_expiry_date ?? ""), [c.id, c.new_expiry_date]);
  const save = useAction(() => api.patch(`/agreements/${ag.id}/cycle`, { new_expiry_date: date || null }), { success: "New end date saved. It applies once the Legal Head approves.", invalidate: TRACKING_KEYS });
  const stop = useAction((note: string) => api.post(`/agreements/${ag.id}/cycle/end`, { outcome: end, note }), { success: "Done. The last approved version stands.", invalidate: TRACKING_KEYS, onSuccess: () => setEnd(null) });
  const renewal = c.reason === "renewal";
  const newVersion = ag.current_version !== c.base_version;
  const legal = ag.capabilities.transition, head = legal && ag.capabilities.decide;
  const locked = ag.status === "awaiting_approval";
  return (
    <div data-testid="cycle-banner" className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-violet-200 bg-violet-50 px-3 py-2.5 text-sm text-violet-950">
      <CalendarClock className="h-4 w-4 shrink-0" />
      <div className="min-w-[16rem] flex-1">
        <p><b>{REASON[c.reason]} review.</b> Version {c.base_version} is still in force{c.expiry_before && <> until {fmtDate(c.expiry_before)}</>}.</p>
        <p className="text-xs text-violet-800">Started by {c.opened_by} on {fmtDate(c.opened_at)}{c.note && `: ${c.note}`}</p>
      </div>
      {legal && !locked ? (
        <div className="flex items-center gap-2"><label htmlFor="new-end" className="text-xs font-medium">New end date{renewal ? "" : " (if it changes)"}</label>
          <Input id="new-end" type="date" className="h-8 w-40" value={date} onChange={(e) => setDate(e.target.value)} />
          <Button size="sm" variant="secondary" disabled={date === (c.new_expiry_date ?? "")} loading={save.isPending} onClick={() => save.mutate(undefined)}>Save</Button></div>
      ) : c.new_expiry_date && <p className="text-xs">New end date: <b>{fmtDate(c.new_expiry_date)}</b></p>}
      {renewal && head && <Button size="sm" variant="secondary" onClick={() => setEnd("not_renewed")}>Do not renew</Button>}
      {(newVersion ? head : legal) && <Button size="sm" variant="ghost" onClick={() => setEnd("withdrawn")}>Cancel this review</Button>}
      <ConfirmDialog open={!!end} onOpenChange={(o) => !o && setEnd(null)} danger={end === "not_renewed"} requireReason loading={stop.isPending}
        title={end === "not_renewed" ? "Do not renew this contract?" : `Cancel this ${c.reason} review?`} confirmLabel={end === "not_renewed" ? "Do not renew" : "Cancel review"}
        message={<>Version {c.base_version}, the last approved one, stays in force{c.expiry_before && <> until {fmtDate(c.expiry_before)}</>}.
          {newVersion && " Later versions are kept but are not approved."}{end === "not_renewed" && ag.renewal_type === "automatic" && " This contract renews by itself, so a task to send the notice will be created if there is still time."}</>}
        onConfirm={(note) => stop.mutate(note)} />
    </div>
  );
}

const CYCLE_STATUS: Record<Cycle["status"], { label: string; tone: Tone }> = { open: { label: "In review", tone: "amber" }, approved: { label: "Approved", tone: "green" }, not_renewed: { label: "Not renewed", tone: "red" }, withdrawn: { label: "Cancelled", tone: "neutral" } };
export function CycleHistory({ agreementId }: { agreementId: string }) {
  const q = useQuery({ queryKey: ["cycles", agreementId], queryFn: () => api.get<Cycle[]>(`/agreements/${agreementId}/cycles`) });
  if (!q.data?.length) return null;
  return (
    <Card><div className="px-5 py-4"><p className="mb-2 text-sm font-semibold">Renewals and amendments</p>
      <ul className="divide-y divide-slate-100">{q.data.map((c) => (
        <li key={c.id} className="space-y-0.5 py-2 text-[0.8125rem]">
          <p className="flex flex-wrap items-center gap-2"><b>{REASON[c.reason]}</b><Badge tone={CYCLE_STATUS[c.status].tone}>{CYCLE_STATUS[c.status].label}</Badge>
            <span className="text-slate-500">Started {fmtDate(c.opened_at)} by {c.opened_by}{c.closed_at && ` · Closed ${fmtDate(c.closed_at)} by ${c.closed_by}`}</span></p>
          {(c.expiry_before || c.new_expiry_date) && <p className="text-slate-600">End date: {fmtDate(c.expiry_before)}{c.new_expiry_date && (c.status === "open" || c.status === "approved") && ` → ${fmtDate(c.new_expiry_date)}`}</p>}
          {c.note && <p className="text-slate-600">{c.note}</p>}{c.closing_note && <p className="text-slate-600">Outcome: {c.closing_note}</p>}
        </li>))}</ul></div></Card>
  );
}
