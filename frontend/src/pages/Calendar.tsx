import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, ChevronLeft, ChevronRight, List } from "lucide-react";
import { Badge, Button, Card, DataTable, PageHeader, type Column } from "@/components/ui";
import { api } from "@/services/api";
import { cn, fmtDate, titleCase } from "@/utils/format";

interface Ev { date: string; type: string; agreement_id: string; title: string; code: string; verified: boolean; risk_level: string | null; days_left: number }
const TONE: Record<string, string> = { expiry: "bg-red-100 text-red-800", renewal: "bg-violet-100 text-violet-800", notice_deadline: "bg-amber-100 text-amber-900", review_deadline: "bg-blue-100 text-blue-800", obligation: "bg-teal-100 text-teal-800", effective: "bg-green-100 text-green-800" };

export default function CalendarPage() {
  const nav = useNavigate();
  const [view, setView] = useState<"month" | "list">("month");
  const [cursor, setCursor] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const [types, setTypes] = useState<string[]>(["expiry", "renewal", "notice_deadline", "review_deadline", "obligation"]);
  const start = view === "month" ? cursor : new Date();
  const end = view === "month" ? new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0) : new Date(Date.now() + 365 * 86400000);
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const q = useQuery({ queryKey: ["calendar", iso(start), iso(end)], queryFn: () => api.get<{ events: Ev[]; reminders: { id: string; status: string }[]; reminder_days: number[] }>(`/calendar?start=${iso(start)}&end=${iso(end)}`) });
  const events = (q.data?.events ?? []).filter((e) => types.includes(e.type));
  const byDay = useMemo(() => { const m: Record<string, Ev[]> = {}; events.forEach((e) => (m[e.date] ??= []).push(e)); return m; }, [events]);
  const open = (e: Ev) => nav(`/agreements/${e.agreement_id}${e.type === "obligation" ? "?tab=obligations" : ""}`);
  const firstDow = (cursor.getDay() + 6) % 7;
  const days = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0).getDate();
  const cells = [...Array(firstDow).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];
  const cols: Column<Ev & { id: string }>[] = [
    { key: "d", header: "Date", cell: (e) => fmtDate(e.date) },
    { key: "t", header: "Event", cell: (e) => <span className={cn("rounded px-1.5 py-0.5 text-xs", TONE[e.type])}>{titleCase(e.type)}</span> },
    { key: "a", header: "Agreement", cell: (e) => <span className="font-medium">{e.title} <span className="text-xs text-slate-400">{e.code}</span></span> },
    { key: "l", header: "Days left", cell: (e) => <span className={e.days_left <= 30 ? "font-semibold text-risk-high" : ""}>{e.days_left}</span> },
    { key: "v", header: "Date status", cell: (e) => (e.verified ? <Badge tone="green">Verified</Badge> : <Badge tone="amber">Needs review</Badge>) },
  ];
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Contract calendar" description={`When contracts expire or renew, and the last day to give notice. You get a reminder ${q.data?.reminder_days.join(", ") ?? "…"} days before. Dates with a dashed border were read by the AI and have not been checked by a person yet.`}
        actions={<div className="flex rounded-md border bg-white p-0.5"><Button size="sm" variant={view === "month" ? "secondary" : "ghost"} onClick={() => setView("month")}><CalendarDays /> Month</Button><Button size="sm" variant={view === "list" ? "secondary" : "ghost"} onClick={() => setView("list")}><List /> List</Button></div>} />
      <div className="mb-3 flex flex-wrap gap-2">{Object.keys(TONE).map((t) => (
        <button key={t} onClick={() => setTypes((x) => (x.includes(t) ? x.filter((y) => y !== t) : [...x, t]))} className={cn("rounded-full border px-3 py-1 text-xs", types.includes(t) ? TONE[t] : "bg-white text-slate-400")}>{titleCase(t)}</button>))}</div>
      {view === "month" ? (
        <Card>
          <div className="flex items-center justify-between border-b px-4 py-3">
            <Button size="iconSm" variant="ghost" aria-label="Previous month" onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() - 1, 1))}><ChevronLeft /></Button>
            <p className="text-sm font-semibold">{cursor.toLocaleDateString("en-IN", { month: "long", year: "numeric" })}</p>
            <Button size="iconSm" variant="ghost" aria-label="Next month" onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1))}><ChevronRight /></Button>
          </div>
          <div className="grid grid-cols-7 border-b bg-slate-50 text-center text-[0.6875rem] font-semibold uppercase text-slate-500">{["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="py-2">{d}</div>)}</div>
          <div className="grid grid-cols-7">{cells.map((d, i) => {
            const key = d ? iso(new Date(cursor.getFullYear(), cursor.getMonth(), d)) : `x${i}`;
            const today = d && key === iso(new Date());
            return (
              <div key={key} className={cn("min-h-[96px] border-b border-r p-1.5", !d && "bg-slate-50/60")}>
                {d && <p className={cn("mb-1 text-xs", today ? "inline-flex h-5 w-5 items-center justify-center rounded-full bg-primary text-white" : "text-slate-500")}>{d}</p>}
                {(byDay[key] ?? []).map((e, j) => <button key={j} onClick={() => open(e)} title={`${titleCase(e.type)}: ${e.title}${e.verified ? "" : " (unverified)"}`}
                  className={cn("mb-0.5 block w-full truncate rounded px-1 py-0.5 text-left text-[0.65625rem]", TONE[e.type], !e.verified && "border border-dashed border-current")}>{e.title}</button>)}
              </div>);
          })}</div>
        </Card>
      ) : <Card><DataTable columns={cols} rows={events.map((e, i) => ({ ...e, id: `${e.agreement_id}-${e.type}-${i}` }))} loading={q.isLoading} onRowClick={open} /></Card>}
    </div>
  );
}
