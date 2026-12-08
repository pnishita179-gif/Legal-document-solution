import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card, DataTable, PageHeader, Pagination, TabPanel, Tabs, Badge, type Column } from "@/components/ui";
import { ClearFilters, FilterChip, SearchBox } from "@/components/common/FilterChip";
import { ModeBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { useDebounce } from "@/hooks";
import type { Paged } from "@/types";
import { fmtDate, titleCase } from "@/utils/format";

interface Log { id: string; at: string; actor: string; action: string; entity_type: string; entity_id: string | null; details: Record<string, unknown>; ip_address: string | null }
interface Run { id: string; at: string; service: string; mode: string; model_id: string | null; status: string; duration_ms: number; attempts: number; error: string | null }

export default function AuditLogs() {
  const [tab, setTab] = useState("audit");
  const [f, setF] = useState({ action: "", entity_type: "", actor: "", date_from: "", date_to: "" });
  const [page, setPage] = useState(1);
  const upd = (k: keyof typeof f, v: string) => { setF({ ...f, [k]: v }); setPage(1); };
  const [runPage, setRunPage] = useState(1);
  const df = useDebounce(f);
  const logs = useQuery({ queryKey: ["audit", df, page], queryFn: () => api.get<Paged<Log>>(`/audit-logs?${new URLSearchParams({ ...df, page: String(page), page_size: "50" })}`) });
  const runs = useQuery({ queryKey: ["ai-runs", runPage], enabled: tab === "ai", queryFn: () => api.get<Paged<Run>>(`/ai-runs?page=${runPage}&page_size=50`) });
  const cols: Column<Log>[] = [
    { key: "at", header: "Time", cell: (l) => <span className="whitespace-nowrap text-xs">{fmtDate(l.at, true)}</span> },
    { key: "actor", header: "Actor", cell: (l) => l.actor },
    { key: "action", header: "Action", cell: (l) => <span className="font-mono text-xs">{l.action}</span> },
    { key: "entity", header: "Entity", cell: (l) => <span className="text-xs">{l.entity_type} <span className="text-slate-400">{l.entity_id?.slice(0, 8)}</span></span> },
    { key: "details", header: "Details (metadata only)", cell: (l) => <span className="text-xs text-slate-500">{JSON.stringify(l.details).slice(0, 140)}</span> },
    { key: "ip", header: "IP", cell: (l) => <span className="text-xs">{l.ip_address ?? "—"}</span> },
  ];
  const rcols: Column<Run>[] = [
    { key: "at", header: "Time", cell: (r) => <span className="text-xs">{fmtDate(r.at, true)}</span> }, { key: "s", header: "Service", cell: (r) => r.service },
    { key: "m", header: "Mode", cell: (r) => <ModeBadge mode={r.mode} /> }, { key: "model", header: "Model", cell: (r) => r.model_id ?? "—" },
    { key: "st", header: "Status", cell: (r) => <Badge tone={r.status === "success" ? "green" : "red"}>{r.status}</Badge> },
    { key: "d", header: "Duration", cell: (r) => `${r.duration_ms} ms` }, { key: "a", header: "Attempts", cell: (r) => r.attempts },
    { key: "e", header: "Error", cell: (r) => <span className="text-xs text-red-700">{r.error ?? ""}</span> },
  ];
  return (
    <div className="mx-auto max-w-[1600px] p-4 sm:p-6">
      <PageHeader title="Audit log" description="A permanent record of who did what and when: uploads, downloads, AI runs, decisions, approvals and setting changes. Contract text is never stored here." />
      <Tabs value={tab} onValueChange={setTab} tabs={[{ value: "audit", label: "Audit trail" }, { value: "ai", label: "AI execution log" }]}>
        <TabPanel value="audit" className="pt-4"><Card>
          <div className="flex flex-wrap items-center gap-2 border-b p-3">
            <SearchBox className="w-56" placeholder="Action contains…" value={f.action} onChange={(v) => upd("action", v)} label="Action" />
            <SearchBox className="w-48" placeholder="Person" value={f.actor} onChange={(v) => upd("actor", v)} label="Actor" />
            <FilterChip label="Entity" value={f.entity_type} onChange={(v) => upd("entity_type", v)}
              options={["agreement", "agreement_version", "risk_finding", "comment_resolution", "word_comment", "user", "role", "system_setting", "risk_rule", "template", "clause_library", "knowledge_document", "report"].map((e) => ({ value: e, label: titleCase(e.replace(/_/g, " ")) }))} />
            <label className="inline-flex h-9 items-center gap-2 rounded-full border border-slate-300 bg-white pl-3.5 pr-2 text-[0.8125rem] text-slate-500">From
              <input type="date" value={f.date_from} onChange={(e) => upd("date_from", e.target.value)} aria-label="From" style={{ boxShadow: "none", outline: "none" }} className="border-0 bg-transparent p-0 text-sm text-slate-800" /></label>
            <label className="inline-flex h-9 items-center gap-2 rounded-full border border-slate-300 bg-white pl-3.5 pr-2 text-[0.8125rem] text-slate-500">To
              <input type="date" value={f.date_to} onChange={(e) => upd("date_to", e.target.value)} aria-label="To" style={{ boxShadow: "none", outline: "none" }} className="border-0 bg-transparent p-0 text-sm text-slate-800" /></label>
            <ClearFilters show={Object.values(f).some(Boolean)} onClear={() => { setF({ action: "", entity_type: "", actor: "", date_from: "", date_to: "" }); setPage(1); }} />
          </div>
          <DataTable columns={cols} rows={logs.data?.items ?? []} loading={logs.isLoading} />
          {logs.data && <Pagination page={logs.data.page} pages={logs.data.pages} total={logs.data.total} pageSize={logs.data.page_size} onPage={setPage} />}
        </Card></TabPanel>
        <TabPanel value="ai" className="pt-4"><Card><DataTable columns={rcols} rows={runs.data?.items ?? []} loading={runs.isLoading} />
          {runs.data && <Pagination page={runs.data.page} pages={runs.data.pages} total={runs.data.total} pageSize={runs.data.page_size} onPage={setRunPage} />}</Card></TabPanel>
      </Tabs>
    </div>
  );
}
