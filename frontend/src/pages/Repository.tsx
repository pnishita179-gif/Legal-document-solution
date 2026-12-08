import { useState, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, Download, ExternalLink, FilePlus2, FileText, Folder, FolderOpen, MoreHorizontal, Upload } from "lucide-react";
import { Badge, Button, Card, Checkbox, DataTable, EmptyState, ErrorState, Input, Menu, MenuContent, MenuItem, MenuTrigger, PageHeader, Pagination, Select, Skeleton, type Column } from "@/components/ui";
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
    { key: "file", header: "File", cell: (f) => (
      <div className="flex min-w-[240px] items-start gap-2.5">
        <FileText className={cn("mt-0.5 h-5 w-5 shrink-0", f.file_kind === "pdf" ? "text-red-500" : "text-blue-600")} />
        <div className="min-w-0">
          <p className="truncate font-medium text-slate-900" title={f.file_name}>{f.file_name}</p>
          <p className="truncate text-xs text-slate-500">{f.title} · <span className="font-mono">{f.agreement_code}</span></p>
        </div>
      </div>) },
    { key: "version", header: "Version", cell: (f) => (
      <div className="flex flex-wrap items-center gap-1 whitespace-nowrap">
        <span>v{f.version_number}</span>
        {f.is_current && <Badge tone="green">Current</Badge>}
        {f.is_signed_copy && <Badge tone="purple">Signed</Badge>}
      </div>) },
    { key: "type", header: "Type", cell: (f) => <span className="text-sm">{f.agreement_type}</span> },
    { key: "counterparty", header: "Counterparty", cell: (f) => f.counterparty || "—" },
    { key: "source", header: "Source", cell: (f) => f.source === "created" ? <Badge tone="blue">Created in the system</Badge> : <Badge tone="neutral">Uploaded</Badge> },
    { key: "status", header: "Status", cell: (f) => <StatusBadge status={f.status} label={f.status_label} /> },
    { key: "size", header: "Size", cell: (f) => <span className="whitespace-nowrap text-xs text-slate-500">{fileSize(f.size_bytes)}</span> },
    { key: "uploaded", header: "Added", cell: (f) => <div className="whitespace-nowrap text-xs text-slate-500"><p>{fmtDate(f.uploaded_at)}</p>{f.uploaded_by && <p>{f.uploaded_by}</p>}</div> },
    { key: "actions", header: "", cell: (f) => (
      <div onClick={(e) => e.stopPropagation()}>
        <Menu><MenuTrigger asChild><Button variant="ghost" size="iconSm" aria-label="Actions"><MoreHorizontal /></Button></MenuTrigger>
          <MenuContent>
            <MenuItem onSelect={() => nav(`/agreements/${f.agreement_id}`)}><ExternalLink /> Open agreement</MenuItem>
            <MenuItem disabled={!can("documents.download")} onSelect={() => download(f)}><Download /> Download file</MenuItem>
          </MenuContent></Menu>
      </div>) },
  ];

  const groupLabel = GROUPS.find((g) => g.key === group)?.label ?? "";
  const data = files.data;
  const tree = folders.data;

  return (
    <div className="mx-auto max-w-[1600px] p-4 sm:p-6">
      <PageHeader title="Document repository" description="Every contract file in one place, sorted into folders. Uploaded files and documents created in the system both land here."
        actions={<>
          {can("agreements.create") && <Button variant="secondary" onClick={() => nav("/create")}><FilePlus2 /> Create document</Button>}
          {can("agreements.create") && <Button onClick={() => nav("/upload")}><Upload /> Upload</Button>}
        </>} />
      <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
        {/* folder tree */}
        <Card className="self-start">
          <div className="border-b p-3">
            <label className="mb-1 block text-xs font-medium text-slate-500" htmlFor="repo-group">Folders by</label>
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
          <div className="flex flex-wrap items-center gap-1 border-b px-4 py-2.5 text-sm">
            <button className="text-slate-500 hover:text-primary" onClick={() => set({ folder: "", sub: "" })}>All documents</button>
            {folder && <><ChevronRight className="h-3.5 w-3.5 text-slate-300" /><span className="text-xs text-slate-400">{groupLabel}:</span>
              <button className={cn(sub ? "text-slate-500 hover:text-primary" : "font-medium text-slate-900")} onClick={() => set({ sub: "" })}>{folder}</button></>}
            {sub && <><ChevronRight className="h-3.5 w-3.5 text-slate-300" /><span className="font-medium text-slate-900">{sub}</span></>}
            {data && <span className="ml-auto text-xs text-slate-400">{data.total} file{data.total === 1 ? "" : "s"}</span>}
          </div>
          <div className="flex flex-wrap items-center gap-2 border-b p-3">
            <Input value={q} onChange={(e) => { setQ(e.target.value); set({ q: e.target.value }); }} placeholder="Search file name, title, ID, counterparty, brand" className="w-full sm:w-72" aria-label="Search files" />
            <Select className="w-auto" aria-label="Source" value={p.source ?? ""} onChange={(e) => set({ source: e.target.value })}>
              <option value="">Uploaded and created</option><option value="uploaded">Uploaded only</option><option value="created">Created in the system only</option>
            </Select>
            <Select className="w-auto" aria-label="Versions" value={p.versions ?? "current"} onChange={(e) => set({ versions: e.target.value === "current" ? "" : e.target.value })}>
              <option value="current">Latest version only</option><option value="all">All versions</option>
            </Select>
            <Select className="w-auto" aria-label="Archived" value={p.archived ?? "false"} onChange={(e) => set({ archived: e.target.value === "false" ? "" : e.target.value, folder: "", sub: "" })}>
              <option value="false">Active</option><option value="true">Archived</option>
            </Select>
            <Checkbox label="Signed copies only" checked={p.signed === "true"} onChange={(e) => set({ signed: e.currentTarget.checked ? "true" : "" })} />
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

function FolderButton({ icon, name, count, active, onClick, small }: { icon: ReactNode; name: string; count?: number; active: boolean; onClick: () => void; small?: boolean }) {
  return (
    <button onClick={onClick} aria-current={active ? "true" : undefined}
      className={cn("flex w-full min-w-0 items-center gap-2 rounded-md px-2 py-1.5 text-left [&_svg]:h-4 [&_svg]:w-4 [&_svg]:shrink-0",
        small && "py-1 text-[0.8125rem]", active ? "bg-primary-soft font-medium text-primary" : "text-slate-700 hover:bg-slate-50")}>
      <span className={active ? "text-primary" : "text-amber-500"}>{icon}</span>
      <span className="min-w-0 flex-1 truncate" title={name}>{name}</span>
      {count !== undefined && <span className="text-xs text-slate-400">{count}</span>}
    </button>
  );
}
