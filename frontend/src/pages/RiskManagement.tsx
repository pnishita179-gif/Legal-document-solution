import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ShieldAlert } from "lucide-react";
import { Button, Card, CardBody, CardHeader, EmptyState, KpiCard, PageHeader, Pagination, Skeleton } from "@/components/ui";
import { Disclaimer } from "@/components/common/domain";
import { ClearFilters, FilterChip, SearchBox } from "@/components/common/FilterChip";
import { api } from "@/services/api";
import { useDebounce } from "@/hooks";
import { useAuth } from "@/services/auth";
import type { Paged, Risk } from "@/types";
import { catLabel } from "@/utils/format";
import { RiskCard } from "./workspace/Panels";

const NOT_DISMISSED = "open,accepted,escalated,modified";

export default function RiskManagement() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [f, setF] = useState({ severity: "", status: NOT_DISMISSED, category: "", q: "" });
  const [page, setPage] = useState(1);
  const upd = (k: keyof typeof f, v: string) => { setF({ ...f, [k]: v }); setPage(1); };
  const dq = useDebounce(f.q);
  const qs = new URLSearchParams({ ...f, q: dq, page: String(page), page_size: "10" });
  const r = useQuery({ queryKey: ["portfolio-risks", qs.toString()], queryFn: () => api.get<Paged<Risk> & { summary: Record<string, number>; by_category: Record<string, number> }>(`/risks?${qs}`) });
  const d = r.data;
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Risks" description="Problems found in the latest version of each contract, such as unlimited liability or long payment terms. Review each one: accept it, change it, escalate it, or dismiss it with a reason."
        actions={can("risk_rules.manage") && <Button variant="secondary" onClick={() => nav("/settings/risk-rules")}>Edit risk rules</Button>} />
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <KpiCard label="High" value={d?.summary.High ?? "—"} icon={<ShieldAlert />} tone="bg-red-50 text-risk-high" accent="from-red-500 to-rose-400" onClick={() => setF({ ...f, severity: "High" })} />
        <KpiCard label="Medium" value={d?.summary.Medium ?? "—"} icon={<ShieldAlert />} tone="bg-amber-50 text-risk-medium" accent="from-amber-500 to-orange-400" onClick={() => setF({ ...f, severity: "Medium" })} />
        <KpiCard label="Low" value={d?.summary.Low ?? "—"} icon={<ShieldAlert />} tone="bg-green-50 text-risk-low" accent="from-emerald-500 to-teal-400" onClick={() => setF({ ...f, severity: "Low" })} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          <Card className="p-3"><div className="flex flex-wrap items-center gap-2">
            <SearchBox className="flex-1 sm:max-w-xs" placeholder="Search risks or agreements" value={f.q} onChange={(v) => upd("q", v)} />
            <FilterChip label="Severity" value={f.severity} onChange={(v) => upd("severity", v)}
              options={[{ value: "High", label: "High", dot: "#ef4444" }, { value: "Medium", label: "Medium", dot: "#f59e0b" }, { value: "Low", label: "Low", dot: "#22c55e" }]} />
            <FilterChip label="Review status" value={f.status} clearTo={NOT_DISMISSED} onChange={(v) => upd("status", v)}
              options={[{ value: "open", label: "Open (unreviewed)" }, { value: "escalated", label: "Escalated" }, { value: "dismissed", label: "Dismissed" }, { value: "", label: "All, including dismissed" }]} />
            <FilterChip label="Category" value={f.category} onChange={(v) => upd("category", v)}
              options={Object.keys(d?.by_category ?? {}).map((c) => ({ value: c, label: catLabel(c) }))} />
            <ClearFilters show={!!(f.severity || f.category || f.status !== NOT_DISMISSED)} onClear={() => { setF({ ...f, severity: "", category: "", status: NOT_DISMISSED }); setPage(1); }} />
          </div></Card>
          <Disclaimer />
          {r.isLoading ? <Skeleton className="h-64" /> : d?.items.length === 0 ? <Card><EmptyState title="No findings match" /></Card> : d?.items.map((x) => (
            <div key={x.id} className="cursor-pointer" onClick={(e) => { if ((e.target as HTMLElement).closest("button")) return; nav(`/agreements/${x.agreement_id}?tab=risks`); }}>
              <RiskCard r={x} canVerify={can("reviews.verify")} compact /></div>))}
          {d && <Card><Pagination page={d.page} pages={d.pages} total={d.total} pageSize={d.page_size} onPage={setPage} /></Card>}
        </div>
        <Card><CardHeader title="Findings by category" /><CardBody className="h-80">
          {d && <ResponsiveContainer><BarChart data={Object.entries(d.by_category).map(([k, v]) => ({ k: catLabel(k), v }))} layout="vertical" margin={{ left: 40 }}>
            <CartesianGrid horizontal={false} stroke="#F1F5F9" /><XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="k" tick={{ fontSize: 11 }} width={110} />
            <Tooltip /><Bar dataKey="v" name="Findings" fill="#2563EB" radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer>}
        </CardBody></Card>
      </div>
    </div>
  );
}
