import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, PlusCircle, Search, X } from "lucide-react";
import { Popover } from "@/components/ui";
import { cn } from "@/utils/format";

/** A rounded search field with a magnifier icon, matching the filter pills. */
export function SearchBox({ value, onChange, placeholder, className, label }: { value: string; onChange: (v: string) => void; placeholder: string; className?: string; label?: string }) {
  return (
    <div className={cn("relative min-w-[14rem]", className)}>
      <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
      <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={label ?? placeholder}
        className="h-9 w-full rounded-full border border-slate-300 bg-white pl-10 pr-8 text-sm shadow-sm placeholder:text-slate-400 hover:border-slate-400" />
      {value && <button type="button" aria-label="Clear search" onClick={() => onChange("")}
        className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"><X className="h-3.5 w-3.5" /></button>}
    </div>
  );
}

/** Two to four choices side by side, one always picked (e.g. Active / Archived). */
export function Segmented<T extends string>({ value, onChange, options, label, className }: { value: T; onChange: (v: T) => void; options: [T, string][]; label: string; className?: string }) {
  return (
    <div className={cn("flex rounded-full bg-slate-100 p-1 text-[0.8125rem] font-medium", className)} role="tablist" aria-label={label}>
      {options.map(([v, l]) => (
        <button key={v || "_"} type="button" role="tab" aria-selected={value === v} onClick={() => onChange(v)}
          className={cn("whitespace-nowrap rounded-full px-3.5 py-1 transition-colors", value === v ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800")}>{l}</button>
      ))}
    </div>
  );
}

/** "Clear filters" link shown only while some filter is on. */
export function ClearFilters({ show, onClear }: { show: boolean; onClear: () => void }) {
  return show ? <button type="button" onClick={onClear} className="ml-1 text-[0.8125rem] font-medium text-slate-500 underline-offset-4 hover:text-slate-900 hover:underline">Clear filters</button> : null;
}

export interface FilterOption { value: string; label: string; group?: string; dot?: string }

/**
 * A small pill that opens a list of choices. Empty it reads "+ Status"; once set it reads "Status: Under review"
 * and gets an × to clear it. Long lists get a search box.
 */
export function FilterChip({ label, value, options, onChange, clearTo = "" }: {
  label: string; value: string; options: FilterOption[]; onChange: (v: string) => void;
  /** The "no filter" value. Usually "", but a page can start from a default view (e.g. "not dismissed"). */
  clearTo?: string;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const searchable = options.length > 8;
  useEffect(() => { if (open && searchable) setTimeout(() => input.current?.focus(), 0); if (!open) setQ(""); }, [open, searchable]);

  const active = value !== clearTo;
  const current = options.find((o) => o.value === value);
  const shown = options.filter((o) => !q || o.label.toLowerCase().includes(q.toLowerCase()));
  const groups = [...new Set(shown.map((o) => o.group ?? ""))];

  return (
    <Popover open={open} onOpenChange={setOpen} align="start" keepFocus trigger={
      <button type="button" aria-label={label}
        className={cn("inline-flex h-9 items-center gap-1.5 rounded-full border px-3.5 text-[0.8125rem] font-medium transition-colors",
          active ? "border-primary/30 bg-primary-soft text-primary hover:bg-primary-soft/70"
                : "border-dashed border-slate-300 bg-white text-slate-600 hover:border-slate-400 hover:bg-slate-50")}>
        {active ? <>
          <span className="text-primary/70">{label}:</span>
          <span className="max-w-[11rem] truncate">{current?.label ?? (value || "All")}</span>
          <span role="button" tabIndex={-1} aria-label={`Clear ${label}`} onClick={(e) => { e.stopPropagation(); onChange(clearTo); }}
            className="-mr-1.5 ml-0.5 rounded-full p-0.5 hover:bg-primary/10"><X className="h-3.5 w-3.5" /></span>
        </> : <><PlusCircle className="h-3.5 w-3.5 text-slate-400" />{label}<ChevronDown className="-mr-1 h-3.5 w-3.5 text-slate-400" /></>}
      </button>
    }>
      <div className="w-64">
        {searchable && (
          <div className="flex items-center gap-2 border-b border-slate-200 px-3">
            <Search className="h-4 w-4 shrink-0 text-slate-400" />
            <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder={`Find ${label.toLowerCase()}…`}
              style={{ boxShadow: "none", outline: "none" }} className="h-10 w-full border-0 bg-transparent p-0 text-sm placeholder:text-slate-400" />
          </div>
        )}
        <div className="max-h-80 overflow-y-auto p-1.5">
          {groups.map((g) => (
            <div key={g || "_"}>
              {g && <p className="px-2.5 pb-1 pt-2 text-[0.6875rem] font-bold uppercase tracking-wider text-slate-400">{g}</p>}
              {shown.filter((o) => (o.group ?? "") === g).map((o) => (
                <button key={o.value} type="button" onClick={() => { onChange(o.value === value ? clearTo : o.value); setOpen(false); }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-slate-700 hover:bg-slate-100">
                  {o.dot && <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: o.dot }} />}
                  <span className="min-w-0 flex-1 truncate">{o.label}</span>
                  {o.value === value && <Check className="h-4 w-4 shrink-0 text-primary" />}
                </button>
              ))}
            </div>
          ))}
          {shown.length === 0 && <p className="px-2.5 py-5 text-center text-sm text-slate-500">Nothing matches.</p>}
        </div>
      </div>
    </Popover>
  );
}
