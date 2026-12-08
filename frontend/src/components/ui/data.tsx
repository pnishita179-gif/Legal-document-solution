/** DataTable (sorting, selection), Pagination, EmptyState, ErrorState, FileDropzone, KPI card, PageHeader. */
import { useRef, useState, type ReactNode } from "react";
import { AlertTriangle, ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown, Inbox, RefreshCw, UploadCloud, X } from "lucide-react";
import { cn, fileSize } from "@/utils/format";
import { Button, Skeleton } from "./core";

export interface Column<T> {
  key: string; header: ReactNode; cell: (row: T) => ReactNode; sortable?: boolean; className?: string; headerClassName?: string;
}

export function DataTable<T extends { id: string }>({ columns, rows, loading, sort, onSort, onRowClick, selectable, selected, onSelectedChange, empty, rowClassName }: {
  columns: Column<T>[]; rows: T[]; loading?: boolean; sort?: { key: string; order: "asc" | "desc" }; onSort?: (key: string) => void;
  onRowClick?: (row: T) => void; selectable?: boolean; selected?: string[]; onSelectedChange?: (ids: string[]) => void; empty?: ReactNode;
  rowClassName?: (row: T) => string;
}) {
  const allSel = selectable && rows.length > 0 && rows.every((r) => selected?.includes(r.id));
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-200 bg-slate-50/70 text-left text-[0.71875rem] font-semibold uppercase tracking-wider text-slate-500">
            {selectable && (
              <th className="w-10 px-4 py-3">
                <input type="checkbox" aria-label="Select all" checked={!!allSel} onChange={() => onSelectedChange?.(allSel ? [] : rows.map((r) => r.id))}
                  className="h-4 w-4 rounded border-slate-300" />
              </th>
            )}
            {columns.map((c) => (
              <th key={c.key} className={cn("whitespace-nowrap px-4 py-3", c.headerClassName)}>
                {c.sortable && onSort ? (
                  <button className="inline-flex items-center gap-1 uppercase tracking-wider hover:text-slate-800" onClick={() => onSort(c.key)}>
                    {c.header}
                    {sort?.key === c.key ? (sort.order === "asc" ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />) : <ChevronsUpDown className="h-3 w-3 opacity-40" />}
                  </button>
                ) : c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {loading ? Array.from({ length: 6 }).map((_, i) => (
            <tr key={i} className="border-b">{(selectable ? [null, ...columns] : columns).map((_, j) => <td key={j} className="px-4 py-3.5"><Skeleton className="h-4 w-full" /></td>)}</tr>
          )) : rows.length === 0 ? (
            <tr><td colSpan={columns.length + (selectable ? 1 : 0)}>{empty ?? <EmptyState title="No records" />}</td></tr>
          ) : rows.map((r) => (
            <tr key={r.id} onClick={() => onRowClick?.(r)}
              className={cn("border-b border-slate-100 transition-colors last:border-0 hover:bg-primary-soft/40", onRowClick && "cursor-pointer", rowClassName?.(r))}>
              {selectable && (
                <td className="px-4 py-3.5" onClick={(e) => e.stopPropagation()}>
                  <input type="checkbox" aria-label="Select row" checked={!!selected?.includes(r.id)} className="h-4 w-4 rounded border-slate-300"
                    onChange={() => onSelectedChange?.(selected?.includes(r.id) ? selected.filter((x) => x !== r.id) : [...(selected ?? []), r.id])} />
                </td>
              )}
              {columns.map((c) => <td key={c.key} className={cn("px-4 py-3.5 align-middle text-slate-700", c.className)}>{c.cell(r)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Pagination({ page, pages, total, pageSize, onPage }: { page: number; pages: number; total: number; pageSize: number; onPage: (p: number) => void }) {
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <div className="flex items-center justify-between border-t px-4 py-3 text-[0.8125rem] text-slate-500">
      <span>{from}–{to} of {total}</span>
      <div className="flex items-center gap-1">
        <Button variant="secondary" size="iconSm" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page"><ChevronLeft /></Button>
        <span className="px-2">Page {page} of {pages}</span>
        <Button variant="secondary" size="iconSm" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page"><ChevronRight /></Button>
      </div>
    </div>
  );
}

export function EmptyState({ icon, title, description, action }: { icon?: ReactNode; title: string; description?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 rounded-2xl bg-gradient-to-br from-slate-100 to-slate-50 p-3.5 text-slate-400 ring-1 ring-slate-200/70">{icon ?? <Inbox className="h-6 w-6" />}</div>
      <p className="text-sm font-medium text-slate-800">{title}</p>
      {description && <p className="mt-1 max-w-md text-[0.8125rem] text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : "Something went wrong";
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-red-100 bg-red-50/50 px-6 py-10 text-center">
      <AlertTriangle className="mb-2 h-6 w-6 text-risk-high" />
      <p className="text-sm font-medium text-red-800">Unable to load</p>
      <p className="mt-1 text-[0.8125rem] text-red-700">{msg}</p>
      {onRetry && <Button variant="secondary" size="sm" className="mt-4" onClick={onRetry}><RefreshCw /> Retry</Button>}
    </div>
  );
}

export function FileDropzone({ files, onFiles, multiple = true, accept = ".docx,.pdf", maxMb = 25 }: {
  files: File[]; onFiles: (f: File[]) => void; multiple?: boolean; accept?: string; maxMb?: number;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const add = (list: FileList | null) => {
    if (!list) return;
    const ok: File[] = [];
    const exts = accept.split(",").map((e) => e.trim().toLowerCase());
    for (const f of Array.from(list)) {
      if (!exts.some((e) => f.name.toLowerCase().endsWith(e))) { setErr(`${f.name}: only ${accept} files are supported`); continue; }
      if (f.size > maxMb * 1024 * 1024) { setErr(`${f.name}: exceeds ${maxMb} MB`); continue; }
      ok.push(f);
    }
    if (ok.length) setErr(null);
    onFiles(multiple ? [...files, ...ok] : ok.slice(0, 1));
  };
  return (
    <div>
      <div role="button" tabIndex={0} onClick={() => ref.current?.click()} onKeyDown={(e) => e.key === "Enter" && ref.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}
        className={cn("flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-12 text-center transition-all",
          drag ? "border-primary bg-primary-soft" : "border-slate-300 bg-gradient-to-b from-white to-slate-50 hover:border-primary/60 hover:bg-primary-soft/30")}>
        <span className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-primary-soft text-primary ring-1 ring-primary/10"><UploadCloud className="h-6 w-6" /></span>
        <p className="text-sm font-medium text-slate-800">Drag and drop {multiple ? "files" : "a file"} here, or click to browse</p>
        <p className="mt-1 text-xs text-slate-500">DOCX, PDF and scanned PDF · up to {maxMb} MB each</p>
        <input ref={ref} type="file" className="hidden" accept={accept} multiple={multiple} onChange={(e) => { add(e.target.files); e.target.value = ""; }} data-testid="file-input" />
      </div>
      {err && <p className="mt-2 text-xs text-risk-high">{err}</p>}
      {files.length > 0 && (
        <ul className="mt-3 divide-y rounded-lg border bg-white shadow-xs">
          {files.map((f, i) => (
            <li key={`${f.name}-${i}`} className="flex items-center justify-between px-3 py-2 text-sm">
              <span className="truncate">{f.name} <span className="text-xs text-slate-400">· {fileSize(f.size)}</span></span>
              <Button variant="ghost" size="iconSm" aria-label={`Remove ${f.name}`} onClick={() => onFiles(files.filter((_, j) => j !== i))}><X /></Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function PageHeader({ title, description, actions, badge }: { title: string; description?: ReactNode; actions?: ReactNode; badge?: ReactNode }) {
  return (
    <div className="mb-7 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <div className="flex items-center gap-2"><h1 className="font-display text-[1.75rem] font-extrabold tracking-tight text-slate-900">{title}</h1>{badge}</div>
        {description && <p className="mt-2 max-w-3xl text-[0.9375rem] text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function KpiCard({ label, value, icon, tone = "text-primary bg-primary-soft", hint, onClick, accent = "from-primary to-violet-500" }: {
  label: string; value: ReactNode; icon: ReactNode; tone?: string; hint?: ReactNode; onClick?: () => void; accent?: string;
}) {
  return (
    <button type="button" onClick={onClick} disabled={!onClick}
      className="group relative flex w-full flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white p-6 text-left shadow-card transition-all duration-200 enabled:hover:-translate-y-1 enabled:hover:border-primary/25 enabled:hover:shadow-lift disabled:cursor-default">
      <span className={cn("absolute inset-x-0 top-0 h-1 bg-gradient-to-r opacity-80", accent)} />
      <div className="flex items-center justify-between gap-3">
        <p className="truncate text-[0.8125rem] font-semibold uppercase tracking-wider text-slate-500">{label}</p>
        <div className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ring-1 ring-inset ring-black/5 [&_svg]:size-[1.35rem]", tone)}>{icon}</div>
      </div>
      <p className="mt-3 font-display text-[2.5rem] font-extrabold leading-none tracking-tight text-slate-900">{value}</p>
      {hint && <p className="mt-3 text-sm text-slate-500">{hint}</p>}
      {onClick && <span className="mt-4 inline-flex items-center gap-1 text-[0.8125rem] font-semibold text-primary opacity-70 transition-all group-hover:gap-2 group-hover:opacity-100">View <ChevronRight className="h-4 w-4" /></span>}
    </button>
  );
}
