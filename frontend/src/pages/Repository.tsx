import { useState, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, Download, FilePlus2, FileText, Folder, FolderOpen, Upload } from "lucide-react";
import { Badge, Button, Card, Checkbox, DataTable, EmptyState, ErrorState, Input, PageHeader, Pagination, Select, Skeleton, type Column } from "@/components/ui";
import { StatusBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { useDebounce } from "@/hooks";
import { useAuth } from "@/services/auth";
import type { Paged, RepoFile, RepoFolders } from "@/types";
import { cn, fileSize, fmtDate } from "@/utils/format";

const GROUPS = [
  { key: "type", label: "Document type" },
  { key: "counterparty", label: "Counterparty" },
  { key: "brand", label: "Brand" },
  { key: "year", label: "Year" },
] as const;

type Row = RepoFile & { id: string };

export default function Repository() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const p = Object.fromEntries(params.entries());
  const group = p.group ?? "type";
  const folder = p.folder ?? "";
  const sub = p.sub ?? "";
  const page = Number(p.page ?? 1);
  const [q, setQ] = useState(p.q ?? "");
  const dq = useDebounce(q);
  const [open, setOpen] = useState<Record<string, boolean>>({});

  const set = (changes: Record<string, string>) => {
    const n = new URLSearchParams(params);
    Object.entries(changes).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k)));
    if (!("page" in changes)) n.delete("page");
    setParams(n);
  };
  const common = { group, source: p.source ?? "", archived: p.archived ?? "false" };
  const folders = useQuery({
    queryKey: ["repository", "folders", common],
    queryFn: () => api.get<RepoFolders>(`/repository/folders?${new URLSearchParams(common)}`),
    placeholderData: keepPreviousData,
  });
  const fqs = new URLSearchParams({ ...common, folder, sub, q: dq, versions: p.versions ?? "current", signed_only: p.signed ?? "false", page: String(page), page_size: "20" });
  const files = useQuery({
    queryKey: ["repository", "files", fqs.toString()],
    queryFn: () => api.get<Paged<RepoFile>>(`/repository/files?${fqs}`),
    placeholderData: keepPreviousData,
  });

  const download = async (f: RepoFile) => {
    const r = await api.get<{ url: string }>(`/agreements/${f.agreement_id}/versions/${f.version_id}/download`);
    window.open(r.url, "_blank", "noopener");
  };

  const cols: Column<Row>[] = [
    { key: "file", header: "Document", className: "w-full max-w-0 min-w-[13rem]", cell: (f) => (
      <div className="flex min-w-0 items-start gap-3">
        <span className={cn("mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg", f.file_kind === "pdf" ? "bg-red-50 text-red-500" : "bg-blue-50 text-blue-600")}>
          <FileText className="h-5 w-5" />
        </span>
        <div className="min-w-0">
          <p className="truncate font-medium text-slate-900" title={f.title}>{f.title}</p>
          <p className="truncate text-xs text-slate-500" title={f.file_name}>{f.file_name}</p>
          <p className="mt-1 truncate text-xs text-slate-400">
            <span className="font-mono">{f.agreement_code}</span> · {f.agreement_type}{f.counterparty ? <> · {f.counterparty}</> : null} · {fileSize(f.size_bytes)}
            {f.source === "created" && <span className="ml-1.5 rounded bg-blue-50 px-1.5 py-px font-medium text-blue-700">Made in Lexora</span>}
          </p>
        </div>
      </div>) },
    { key: "version", header: "Version", headerClassName: "text-center", className: "text-center", cell: (f) => (
      <div className="inline-flex flex-col items-center gap-1">
        <span title={`Version ${f.version_number}${f.is_current ? " (latest)" : " (older version)"}`}
          className={cn("inline-flex h-7 min-w-[2.25rem] items-center justify-center rounded-md border px-2 font-mono text-xs font-semibold",
            f.is_signed_copy ? "border-purple-200 bg-purple-50 text-purple-700" : f.is_current ? "border-slate-200 bg-white text-slate-700" : "border-dashed border-slate-300 bg-slate-50 text-slate-400")}>
          v{f.version_number}
        </span>
        {f.is_signed_copy && <span className="whitespace-nowrap text-[0.6875rem] font-medium text-purple-600">Signed</span>}
        {!f.is_current && <span className="whitespace-nowrap text-[0.6875rem] text-slate-400">Older</span>}
      </div>) },
    { key: "added", header: "Added by", cell: (f) => (
      <div className="flex items-center gap-2.5 whitespace-nowrap">
        <span title={f.uploaded_by || "System"} className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary-soft text-[0.6875rem] font-semibold text-primary">
          {initials(f.uploaded_by)}
        </span>
        <div className="leading-tight">
          <p className="hidden text-sm text-slate-800 2xl:block">{f.uploaded_by || "System"}</p>
          <p className="text-xs text-slate-500 2xl:mt-0.5">{fmtDate(f.uploaded_at)}</p>
        </div>
      </div>) },
    { key: "status", header: "Status", cell: (f) => <StatusBadge status={f.status} label={f.status_label} /> },
    { key: "actions", header: "", cell: (f) => (
      <div onClick={(e) => e.stopPropagation()}>
        {can("documents.download") && <Button variant="ghost" size="iconSm" aria-label="Download file" title="Download file" onClick={() => download(f)}><Download /></Button>}
      </div>) },
  ];

  const groupLabel = GROUPS.find((g) => g.key === group)?.label ?? "";
  const data = files.data;
  const tree = folders.data;

  return (
    <div className="mx-auto max-w-[1600px] p-4 sm:p-6">
      <PageHeader title="Document repository" description="Every contract file in one place. Pick a folder on the left, or search."
        actions={<>
          {can("agreements.create") && <Button variant="secondary" onClick={() => nav("/create")}><FilePlus2 /> Create document</Button>}
          {can("agreements.create") && <Button onClick={() => nav("/upload")}><Upload /> Upload</Button>}
        </>} />
      <div className="grid gap-4 lg:grid-cols-[220px_minmax(0,1fr)] 2xl:grid-cols-[280px_minmax(0,1fr)]">
        {/* folder tree */}
        <Card className="self-start">
          <div className="border-b p-3">
            <label className="mb-1 block text-xs font-medium text-slate-500" htmlFor="repo-group">Sort folders by</label>
            <Select id="repo-group" value={group} onChange={(e) => set({ group: e.target.value, folder: "", sub: "" })}>
              {GROUPS.map((g) => <option key={g.key} value={g.key}>{g.label}</option>)}
            </Select>
          </div>
          <nav className="max-h-[65vh] overflow-y-auto p-2 text-sm" aria-label="Folders">
            <FolderButton icon={folder ? <Folder /> : <FolderOpen />} name="All documents" count={tree?.total} active={!folder} onClick={() => set({ folder: "", sub: "" })} />
            {folders.isLoading && <div className="space-y-2 p-2">{[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-6" />)}</div>}
            {folders.isError && <div className="p-2"><ErrorState error={folders.error} onRetry={() => folders.refetch()} /></div>}
            {tree?.folders.length === 0 && <p className="p-3 text-xs text-slate-400">No documents yet.</p>}
            {tree?.folders.map((f) => {
              const expanded = open[f.name] ?? folder === f.name;
              const hasKids = f.children.length > 0;
              return (
                <div key={f.name}>
                  <div className="flex items-center">
                    {hasKids
                      ? <button className="rounded p-0.5 text-slate-400 hover:bg-slate-100" aria-label={expanded ? "Collapse" : "Expand"} onClick={() => setOpen({ ...open, [f.name]: !expanded })}>
                          {expanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}</button>
                      : <span className="w-5" />}
                    <FolderButton icon={folder === f.name ? <FolderOpen /> : <Folder />} name={f.name} count={f.count} active={folder === f.name && !sub}
                      onClick={() => { set({ folder: f.name, sub: "" }); setOpen({ ...open, [f.name]: true }); }} />
                  </div>
                  {hasKids && expanded && (
                    <div className="ml-6 border-l pl-1">
                      {f.children.map((c) => (
                        <FolderButton key={c.name} icon={<Folder />} name={c.name} count={c.count} small active={folder === f.name && sub === c.name}
                          onClick={() => set({ folder: f.name, sub: c.name })} />
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </nav>
        </Card>

        {/* files */}
        <Card className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 border-b px-4 py-3">
            <FolderOpen className="h-5 w-5 shrink-0 text-amber-500" />
            <div className="flex min-w-0 flex-wrap items-center gap-1 text-[0.9375rem]">
              {folder
                ? <button className="text-slate-500 hover:text-primary" onClick={() => set({ folder: "", sub: "" })}>All documents</button>
                : <span className="font-semibold text-slate-900">All documents</span>}
              {folder && <><ChevronRight className="h-4 w-4 text-slate-300" />
                {sub ? <button className="text-slate-500 hover:text-primary" onClick={() => set({ sub: "" })}>{folder}</button>
                  : <span className="font-semibold text-slate-900">{folder}</span>}</>}
              {sub && <><ChevronRight className="h-4 w-4 text-slate-300" /><span className="font-semibold text-slate-900">{sub}</span></>}
            </div>
            {data && <Badge tone="neutral">{data.total} file{data.total === 1 ? "" : "s"}</Badge>}
            {folder && <span className="ml-auto text-xs text-slate-400">Folders by {groupLabel.toLowerCase()}</span>}
          </div>
          <div className="flex flex-wrap items-center gap-2 border-b bg-slate-50/60 px-4 py-3">
            <Input value={q} onChange={(e) => { setQ(e.target.value); set({ q: e.target.value }); }} placeholder="Search by name, ID or company" className="min-w-[14rem] flex-1" aria-label="Search files" />
            <Select className="w-auto" aria-label="Show which versions" value={p.versions ?? "current"} onChange={(e) => set({ versions: e.target.value === "current" ? "" : e.target.value })}>
              <option value="current">Latest version</option><option value="all">All versions</option>
            </Select>
            <Select className="w-auto" aria-label="How it was added" value={p.source ?? ""} onChange={(e) => set({ source: e.target.value })}>
              <option value="">Uploaded + made here</option><option value="uploaded">Uploaded</option><option value="created">Made here</option>
            </Select>
            <Select className="w-auto" aria-label="Active or archived" value={p.archived ?? "false"} onChange={(e) => set({ archived: e.target.value === "false" ? "" : e.target.value, folder: "", sub: "" })}>
              <option value="false">Active</option><option value="true">Archived</option>
            </Select>
            <div className="whitespace-nowrap"><Checkbox label="Signed only" checked={p.signed === "true"} onChange={(e) => set({ signed: e.currentTarget.checked ? "true" : "" })} /></div>
          </div>
          {files.isError ? <div className="p-4"><ErrorState error={files.error} onRetry={() => files.refetch()} /></div> : (
            <DataTable columns={cols} rows={(data?.items ?? []).map((f) => ({ ...f, id: f.version_id }))} loading={files.isLoading}
              onRowClick={(f) => nav(`/agreements/${f.agreement_id}`)}
              empty={<EmptyState icon={<FolderOpen className="h-6 w-6" />} title="No files here" description="Try another folder, clear the search, or upload a document." />} />
          )}
          {data && <Pagination page={data.page} pages={data.pages} total={data.total} pageSize={data.page_size} onPage={(n) => set({ page: String(n) })} />}
        </Card>
      </div>
    </div>
  );
}

function initials(name?: string | null) {
  if (!name) return "—";
  const parts = name.trim().split(/\s+/);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

function FolderButton({ icon, name, count, active, onClick, small }: { icon: ReactNode; name: string; count?: number; active: boolean; onClick: () => void; small?: boolean }) {
  return (
    <button onClick={onClick} aria-current={active ? "true" : undefined}
      className={cn("flex w-full min-w-0 items-center gap-2 rounded-md px-2 py-1.5 text-left [&_svg]:h-4 [&_svg]:w-4 [&_svg]:shrink-0",
        small && "py-1 text-[0.8125rem]", active ? "bg-primary-soft font-medium text-primary" : "text-slate-700 hover:bg-slate-50")}>
      <span className={active ? "text-primary" : "text-amber-500"}>{icon}</span>
      <span className="min-w-0 flex-1 leading-snug [overflow-wrap:anywhere]" title={name}>{name}</span>
      {count !== undefined && <span className="text-xs text-slate-400">{count}</span>}
    </button>
  );
}
