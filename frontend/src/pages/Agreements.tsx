import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Archive, ArchiveRestore, Download, ExternalLink, LayoutGrid, MoreHorizontal, Rows3, Search, SlidersHorizontal, Trash2, Upload, UserPlus } from "lucide-react";
import { Badge, Button, Card, ConfirmDialog, DataTable, Dialog, EmptyState, ErrorState, Input, Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger, PageHeader, Pagination, Select, type Column } from "@/components/ui";
import { RISK_HEX, RiskBadge, StatusBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { useAction, useBrands, useDebounce, useDepartments, useTaxonomy, useUsers } from "@/hooks";
import { FilterChip } from "@/components/common/FilterChip";
import { useAuth } from "@/services/auth";
import type { Agreement, Paged } from "@/types";
import { cn, fmtDate, relTime, titleCase } from "@/utils/format";

const FILTER_KEYS = ["status", "risk_level", "agreement_type", "document_family", "brand", "therapy_area", "plant", "department_id"];
const STATUSES = ["ai_review_completed", "assigned_for_legal_review", "under_review", "changes_requested", "revised_version_uploaded", "re_analysis",
  "awaiting_approval", "approved", "rejected", "processing", "processing_failed"];

export default function Agreements() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const [view, setView] = useState<"table" | "grid">(() => (localStorage.getItem("lexora.view") as "table" | "grid") ?? "table");
  const [q, setQ] = useState(params.get("q") ?? "");
  const dq = useDebounce(q);
  const [selected, setSelected] = useState<string[]>([]);
  const [confirm, setConfirm] = useState<{ action: "delete" | "archive"; ids: string[] } | null>(null);
  const [assignOpen, setAssignOpen] = useState(false);
  const [reviewer, setReviewer] = useState("");
  const { data: depts } = useDepartments();
  const { data: tax } = useTaxonomy();
  const { data: brandList } = useBrands();
  const { data: users } = useUsers("Legal Reviewer");

  const p = Object.fromEntries(params.entries());
  const page = Number(p.page ?? 1);
  const sort = { key: p.sort ?? "updated_at", order: (p.order ?? "desc") as "asc" | "desc" };
  const set = (k: string, v: string) => { const n = new URLSearchParams(params); v ? n.set(k, v) : n.delete(k); if (k !== "page") n.delete("page"); setParams(n); };
  const qs = new URLSearchParams({ ...p, q: dq, page: String(page), page_size: "15" });
  const list = useQuery({ queryKey: ["agreements", qs.toString()], queryFn: () => api.get<Paged<Agreement>>(`/agreements?${qs}`) });

  const bulk = useAction((v: { action: string; ids: string[]; reviewer_id?: string }) => api.post<{ processed: number }>("/agreements/bulk", v),
    { success: (r) => `${r.processed} agreement(s) updated`, invalidate: [["agreements"], ["dashboard"]], onSuccess: () => { setSelected([]); setConfirm(null); setAssignOpen(false); } });
  const download = async (a: Agreement) => {
    const r = await api.get<{ url: string }>(`/agreements/${a.id}/versions/${a.current_version_id}/download`);
    window.open(r.url, "_blank", "noopener");
  };

  const cols: Column<Agreement>[] = [
    { key: "title", header: "Agreement", sortable: true, cell: (a) => (
      <div className="min-w-[220px]"><p className="font-medium text-slate-900">{a.title}</p>
        <div className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500">{a.is_demo && <Badge tone="amber">Demo</Badge>}{a.tags.filter((t) => t !== "created-in-lexora").slice(0, 2).map((t) => <span key={t}>#{t}</span>)}</div></div>) },
    { key: "agreement_code", header: "ID", sortable: true, cell: (a) => <span className="whitespace-nowrap rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[0.71875rem] text-slate-600">{a.agreement_code}</span> },
    { key: "agreement_type", header: "Type", sortable: true, cell: (a) => <div><p>{a.agreement_type}</p>{a.document_family && <p className="text-[0.6875rem] text-slate-400">{a.document_family}</p>}</div> },
    { key: "brands", header: "Brand", cell: (a) => a.brands.length ? <div className="flex max-w-[180px] flex-wrap gap-1">{a.brands.slice(0, 3).map((b) => <span key={b} className="rounded border border-[#C9D6E6] px-1.5 py-px text-[10px] font-semibold uppercase tracking-wider text-[#244A75]">{b}</span>)}{a.brands.length > 3 && <span className="text-xs text-slate-400">+{a.brands.length - 3}</span>}</div> : <span className="text-slate-300">—</span> },
    { key: "counterparty", header: "Counterparty", sortable: true, cell: (a) => a.counterparty || "—" },
    { key: "department", header: "Department", cell: (a) => a.department ?? "—" },
    { key: "version", header: "Version", cell: (a) => a.current_version ? `v${a.current_version}` : "—" },
    { key: "risk_score", header: "Risk", sortable: true, cell: (a) => <RiskBadge level={a.risk_level} score={a.risk_score} /> },
    { key: "status", header: "Review status", sortable: true, cell: (a) => <StatusBadge status={a.status} label={a.status_label} /> },
    { key: "reviewer", header: "Reviewer", cell: (a) => a.assigned_reviewer?.full_name ?? <span className="text-slate-400">Unassigned</span> },
    { key: "effective_date", header: "Effective", sortable: true, cell: (a) => fmtDate(a.effective_date) },
    { key: "expiry_date", header: "Expiry", sortable: true, cell: (a) => <span>{fmtDate(a.expiry_date)}{a.expiry_date && !a.dates_verified && <span className="ml-1 text-[0.625rem] text-amber-600">unverified</span>}</span> },
    { key: "updated_at", header: "Updated", sortable: true, cell: (a) => <span className="text-xs text-slate-500">{relTime(a.updated_at)}</span> },
    { key: "actions", header: "", cell: (a) => (
      <div onClick={(e) => e.stopPropagation()}>
        <Menu><MenuTrigger asChild><Button variant="ghost" size="iconSm" aria-label="Actions"><MoreHorizontal /></Button></MenuTrigger>
          <MenuContent>
            <MenuItem onSelect={() => nav(`/agreements/${a.id}`)}><ExternalLink /> Open workspace</MenuItem>
            <MenuItem disabled={!can("documents.download") || !a.current_version_id} onSelect={() => download(a)}><Download /> Download original</MenuItem>
            {can("agreements.archive") && <MenuItem onSelect={() => bulk.mutate({ action: a.is_archived ? "unarchive" : "archive", ids: [a.id] })}>{a.is_archived ? <><ArchiveRestore /> Unarchive</> : <><Archive /> Archive</>}</MenuItem>}
            {can("agreements.delete") && <><MenuSeparator /><MenuItem danger onSelect={() => setConfirm({ action: "delete", ids: [a.id] })}><Trash2 /> Delete permanently</MenuItem></>}
          </MenuContent></Menu>
      </div>) },
  ];

  const data = list.data;
  return (
    <div className="mx-auto max-w-[1600px] p-4 sm:p-6">
      <PageHeader title="Agreements" description="Every contract in one place, with all its versions. Click a contract to open it."
        actions={<>
          <div className="flex rounded-md border bg-white p-0.5">
            <Button size="iconSm" variant={view === "table" ? "secondary" : "ghost"} aria-label="Table view" onClick={() => { setView("table"); localStorage.setItem("lexora.view", "table"); }}><Rows3 /></Button>
            <Button size="iconSm" variant={view === "grid" ? "secondary" : "ghost"} aria-label="Grid view" onClick={() => { setView("grid"); localStorage.setItem("lexora.view", "grid"); }}><LayoutGrid /></Button>
          </div>
          {can("agreements.create") && <Button onClick={() => nav("/upload")}><Upload /> Upload</Button>}
        </>} />
      <Card>
        <div className="space-y-3 border-b p-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-[16rem] flex-1 sm:max-w-md">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <Input value={q} onChange={(e) => { setQ(e.target.value); set("q", e.target.value); }} placeholder="Search by title, ID, counterparty or brand"
                className="rounded-full pl-10" aria-label="Search agreements" />
            </div>
            <div className="ml-auto flex rounded-full bg-slate-100 p-1 text-[0.8125rem] font-medium" role="tablist" aria-label="Archived">
              {[["", "Active"], ["true", "Archived"]].map(([v, l]) => (
                <button key={l} role="tab" aria-selected={(p.archived ?? "") === v} onClick={() => set("archived", v)}
                  className={cn("rounded-full px-4 py-1.5 transition-colors", (p.archived ?? "") === v ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800")}>{l}</button>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <SlidersHorizontal className="mr-1 h-4 w-4 text-slate-400" />
            <FilterChip label="Status" value={p.status ?? ""} onChange={(v) => set("status", v)}
              options={[...STATUSES.map((s) => ({ value: s, label: titleCase(s.replace(/_/g, " ")) })), ...(p.status?.includes(",") ? [{ value: p.status, label: "Selected group" }] : [])]} />
            <FilterChip label="Risk" value={p.risk_level ?? ""} onChange={(v) => set("risk_level", v)}
              options={[{ value: "High", label: "High", dot: "#B4473C" }, { value: "Medium", label: "Medium", dot: "#C48B2E" }, { value: "Low", label: "Low", dot: "#3D8B66" }]} />
            <FilterChip label="Type" value={p.agreement_type ?? ""} onChange={(v) => set("agreement_type", v)}
              options={[...(tax?.families ?? []).flatMap((f) => f.types.map((t) => ({ value: t, label: t, group: f.name }))), { value: "Other", label: "Other", group: "Other" }]} />
            <FilterChip label="Family" value={p.document_family ?? ""} onChange={(v) => set("document_family", v)}
              options={(tax?.families ?? []).map((f) => ({ value: f.name, label: f.name }))} />
            <FilterChip label="Brand" value={p.brand ?? ""} onChange={(v) => set("brand", v)}
              options={(brandList ?? []).map((b) => ({ value: b.name, label: b.name }))} />
            <FilterChip label="Therapy area" value={p.therapy_area ?? ""} onChange={(v) => set("therapy_area", v)}
              options={(tax?.therapy_areas ?? []).map((t) => ({ value: t, label: t }))} />
            <FilterChip label="Plant" value={p.plant ?? ""} onChange={(v) => set("plant", v)}
              options={(tax?.plants ?? []).map((t) => ({ value: t, label: t }))} />
            <FilterChip label="Department" value={p.department_id ?? ""} onChange={(v) => set("department_id", v)}
              options={(depts ?? []).map((d) => ({ value: d.id, label: d.name }))} />
            {FILTER_KEYS.some((k) => p[k]) && (
              <button onClick={() => { const n = new URLSearchParams(params); FILTER_KEYS.forEach((k) => n.delete(k)); n.delete("page"); setParams(n); }}
                className="ml-1 text-[0.8125rem] font-medium text-slate-500 underline-offset-4 hover:text-slate-900 hover:underline">Clear filters</button>
            )}
            {data && <span className="ml-auto text-[0.8125rem] text-slate-500">{data.total.toLocaleString()} {data.total === 1 ? "agreement" : "agreements"}</span>}
          </div>
        </div>
        {selected.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 border-b bg-primary-soft/60 px-4 py-2 text-sm">
            <span className="font-medium">{selected.length} selected</span>
            {can("workflow.assign") && <Button size="sm" variant="secondary" onClick={() => setAssignOpen(true)}><UserPlus /> Assign reviewer</Button>}
            {can("agreements.archive") && <Button size="sm" variant="secondary" onClick={() => bulk.mutate({ action: p.archived === "true" ? "unarchive" : "archive", ids: selected })}><Archive /> {p.archived === "true" ? "Unarchive" : "Archive"}</Button>}
            {can("agreements.delete") && <Button size="sm" variant="outlineDanger" onClick={() => setConfirm({ action: "delete", ids: selected })}><Trash2 /> Delete</Button>}
            <Button size="sm" variant="ghost" onClick={() => setSelected([])}>Clear selection</Button>
          </div>
        )}
        {list.isError ? <div className="p-4"><ErrorState error={list.error} onRetry={() => list.refetch()} /></div> : view === "table" ? (
          <DataTable columns={cols} rows={data?.items ?? []} loading={list.isLoading} sort={sort} selectable={can("agreements.archive") || can("workflow.assign")}
            selected={selected} onSelectedChange={setSelected} onRowClick={(a) => nav(`/agreements/${a.id}`)}
            onSort={(k) => { const n = new URLSearchParams(params); n.set("sort", k); n.set("order", sort.key === k && sort.order === "desc" ? "asc" : "desc"); setParams(n); }}
            empty={<EmptyState title="No agreements match" description="Adjust filters or upload a new agreement." />} />
        ) : (
          <div className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
            {data?.items.length === 0 && <div className="col-span-full"><EmptyState title="No agreements match" /></div>}
            {data?.items.map((a) => (
              <button key={a.id} onClick={() => nav(`/agreements/${a.id}`)} title={a.title}
                className="relative flex h-[9.5rem] min-w-0 flex-col overflow-hidden rounded-lg border border-slate-200 bg-white p-4 pl-5 text-left shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition hover:-translate-y-px hover:border-slate-300 hover:shadow-md">
                <span aria-hidden className="absolute inset-y-0 left-0 w-[3px]" style={{ background: (a.risk_level && RISK_HEX[a.risk_level]) || "#CBD5E1" }} />
                <div className="flex items-start justify-between gap-2">
                  <p className="line-clamp-2 min-h-[2.75rem] min-w-0 font-medium leading-snug [overflow-wrap:anywhere]">{a.title}</p>
                  <span className="shrink-0"><RiskBadge level={a.risk_level} score={a.risk_score} /></span>
                </div>
                <p className="mt-1 truncate text-xs text-slate-500">{a.agreement_code} · {a.agreement_type} · v{a.current_version}</p>
                <p className="mt-0.5 flex min-w-0 items-center gap-1.5 text-xs text-slate-500">
                  <span className="truncate">{a.counterparty || "—"}</span>
                  {a.brands.slice(0, 2).map((b) => <span key={b} className="shrink-0 rounded border border-[#C9D6E6] px-1.5 py-px text-[10px] font-semibold uppercase tracking-wider text-[#244A75]">{b}</span>)}
                  {a.brands.length > 2 && <span className="shrink-0 text-[10px] text-slate-400">+{a.brands.length - 2}</span>}
                </p>
                <div className="mt-auto flex items-center justify-between gap-2 pt-2"><span className="min-w-0 overflow-hidden [&>span]:max-w-full [&>span]:overflow-hidden [&>span]:text-ellipsis"><StatusBadge status={a.status} label={a.status_label} /></span><span className="shrink-0 text-xs text-slate-400">{a.expiry_date ? `Expires ${fmtDate(a.expiry_date)}` : "No expiry"}</span></div>
              </button>
            ))}
          </div>
        )}
        {data && <Pagination page={data.page} pages={data.pages} total={data.total} pageSize={data.page_size} onPage={(n) => set("page", String(n))} />}
      </Card>
      <ConfirmDialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)} danger title="Delete agreements permanently?" confirmLabel="Delete"
        message={<>This removes {confirm?.ids.length} agreement(s), all versions, stored files and review history. This cannot be undone. Consider archiving instead.</>}
        loading={bulk.isPending} onConfirm={() => confirm && bulk.mutate({ action: "delete", ids: confirm.ids })} />
      <Dialog open={assignOpen} onOpenChange={setAssignOpen} title="Assign legal reviewer" size="sm"
        footer={<><Button variant="secondary" onClick={() => setAssignOpen(false)}>Cancel</Button><Button disabled={!reviewer} loading={bulk.isPending} onClick={() => bulk.mutate({ action: "assign", ids: selected, reviewer_id: reviewer })}>Assign</Button></>}>
        <Select value={reviewer} onChange={(e) => setReviewer(e.target.value)} aria-label="Reviewer"><option value="">Select reviewer…</option>{users?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>
      </Dialog>
    </div>
  );
}

