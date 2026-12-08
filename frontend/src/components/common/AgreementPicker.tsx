import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, ChevronDown, Loader2, Search } from "lucide-react";
import { Popover } from "@/components/ui";
import { useDebounce } from "@/hooks";
import { api } from "@/services/api";
import type { Agreement, Paged } from "@/types";
import { cn } from "@/utils/format";

/**
 * Pick one agreement by typing. Only the 20 best matches are loaded at a time, so this works the same
 * with 10 agreements or 10,000. With nothing typed it shows the most recently updated ones.
 */
export function AgreementPicker({ value, onChange, placeholder = "Select agreement…", allLabel, detail, filter, className, ariaLabel = "Agreement" }: {
  value: string;
  onChange: (id: string) => void;
  placeholder?: string;
  /** When set, the first row is this label and picking it clears the selection (value ""). */
  allLabel?: string;
  /** Small grey text shown under each title. */
  detail?: (a: Agreement) => string;
  /** Hide some results (e.g. the agreement you are already on). */
  filter?: (a: Agreement) => boolean;
  className?: string;
  ariaLabel?: string;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [hi, setHi] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const dq = useDebounce(q.trim(), 250);

  const list = useQuery({
    queryKey: ["agreement-picker", dq], enabled: open, staleTime: 30_000,
    queryFn: () => api.get<Paged<Agreement>>(`/agreements?page_size=20&sort=updated_at&order=desc${dq ? `&q=${encodeURIComponent(dq)}` : ""}`),
  });
  // the selected agreement may not be in the current 20 results, so look its title up on its own
  const picked = useQuery({ queryKey: ["agreement", value], enabled: !!value, staleTime: 60_000, queryFn: () => api.get<Agreement>(`/agreements/${value}`) });

  const rows = (list.data?.items ?? []).filter((a) => !filter || filter(a));
  const items: { id: string; title: string; sub?: string }[] = [
    ...(allLabel && !dq ? [{ id: "", title: allLabel }] : []),
    ...rows.map((a) => ({ id: a.id, title: a.title, sub: detail ? detail(a) : `${a.agreement_code}${a.counterparty ? ` · ${a.counterparty}` : ""}` })),
  ];
  const total = list.data?.total ?? 0;

  useEffect(() => { setHi(0); }, [dq, open]);
  useEffect(() => { if (open) setTimeout(() => input.current?.focus(), 0); else setQ(""); }, [open]);

  const choose = (id: string) => { onChange(id); setOpen(false); };
  const label = value ? (picked.data?.title ?? "Loading…") : (allLabel ?? placeholder);

  return (
    <Popover open={open} onOpenChange={setOpen} align="end" keepFocus trigger={
      <button type="button" aria-label={ariaLabel} aria-haspopup="listbox"
        className={cn("flex h-10 w-full items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 text-left text-sm shadow-sm outline-none transition-colors hover:border-slate-400 focus-visible:ring-2 focus-visible:ring-primary/30",
          !value && !allLabel && "text-slate-500", className)}>
        <span className="min-w-0 flex-1 truncate">{label}</span>
        <ChevronDown className="h-4 w-4 shrink-0 text-slate-400" />
      </button>
    }>
      <div className="w-[min(28rem,calc(100vw-2rem))]">
        <div className="flex items-center gap-2 border-b border-slate-200 px-3">
          <Search className="h-4 w-4 shrink-0 text-slate-400" />
          <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type a title, code, counterparty or brand…"
            style={{ boxShadow: "none", outline: "none" }}
            className="h-11 w-full border-0 bg-transparent p-0 text-sm placeholder:text-slate-400" role="combobox" aria-expanded
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setHi((h) => Math.min(h + 1, items.length - 1)); }
              else if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => Math.max(h - 1, 0)); }
              else if (e.key === "Enter" && items[hi]) { e.preventDefault(); choose(items[hi].id); }
            }} />
          {list.isFetching && <Loader2 className="h-4 w-4 shrink-0 animate-spin text-slate-400" />}
        </div>
        <ul role="listbox" className="max-h-80 overflow-y-auto p-1.5">
          {items.map((it, i) => (
            <li key={it.id || "all"} role="option" aria-selected={it.id === value}>
              {!dq && rows[0]?.id === it.id && <p className="px-2.5 pb-1 pt-2 text-[0.6875rem] font-bold uppercase tracking-wider text-slate-400">Recently updated</p>}
              <button type="button" onMouseEnter={() => setHi(i)} onClick={() => choose(it.id)}
                className={cn("flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left", i === hi && "bg-slate-100")}>
                <span className="min-w-0 flex-1">
                  <span className={cn("block truncate text-sm", it.id ? "text-slate-900" : "font-semibold text-primary")}>{it.title}</span>
                  {it.sub && <span className="block truncate text-xs text-slate-500">{it.sub}</span>}
                </span>
                {it.id === value && <Check className="mt-0.5 h-4 w-4 shrink-0 text-primary" />}
              </button>
            </li>
          ))}
          {!list.isLoading && rows.length === 0 && <li className="px-2.5 py-6 text-center text-sm text-slate-500">No agreements match “{dq}”.</li>}
        </ul>
        {total > rows.length && <p className="border-t border-slate-200 px-3 py-2 text-xs text-slate-500">Showing {rows.length} of {total.toLocaleString()}. Type to narrow down.</p>}
      </div>
    </Popover>
  );
}
