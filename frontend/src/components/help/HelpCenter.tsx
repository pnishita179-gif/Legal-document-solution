import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, ChevronDown, CircleHelp, Search, Sparkles } from "lucide-react";
import { Button, Dialog } from "@/components/ui";
import { useAuth } from "@/services/auth";
import { cn } from "@/utils/format";
import { can as allowedFor, JOURNEY, ROLE_GUIDE, TASKS, TOPIC_LABEL, TOPICS, type HelpTask } from "./content";

/** Opens the Help panel from anywhere, optionally on a search or one task: openHelp("objection"). */
export const openHelp = (query = "") => window.dispatchEvent(new CustomEvent("lexora:help", { detail: query }));

/** The numbered "how a contract moves" strip. `current` highlights one step (0-based). */
export function Journey({ current, compact }: { current?: number; compact?: boolean }) {
  return (
    <ol className={cn("grid gap-2", compact ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-2 sm:grid-cols-4 lg:grid-cols-8")}>
      {JOURNEY.map((s, i) => (
        <li key={s.title} className={cn("rounded-lg border px-3 py-2", i === current ? "border-primary bg-primary-soft" : "border-slate-200 bg-white")}>
          <p className="flex items-center gap-1.5 text-[0.8125rem] font-semibold text-slate-800">
            <span className={cn("flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[0.6875rem] font-bold", i === current ? "bg-primary text-white" : "bg-slate-100 text-slate-600")}>{i + 1}</span>
            {s.title}
          </p>
          <p className="mt-1 text-[0.75rem] leading-snug text-slate-500">{s.text}</p>
        </li>
      ))}
    </ol>
  );
}

/** "You are X. What you do: …" for the signed-in user's first role. */
export function RoleCard({ onGo }: { onGo?: () => void }) {
  const { user } = useAuth();
  const nav = useNavigate();
  const role = user?.roles.find((r) => ROLE_GUIDE[r]) ?? "";
  const g = ROLE_GUIDE[role];
  if (!g) return null;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-primary/20 bg-primary-soft/60 px-4 py-3">
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-slate-900">You are signed in as {user?.full_name} · {role}</p>
        <p className="mt-0.5 text-[0.8125rem] text-slate-600">{g.does}</p>
      </div>
      <Button size="sm" onClick={() => { onGo?.(); nav(g.start.to); }}>{g.start.label} <ArrowRight /></Button>
    </div>
  );
}

function TaskRow({ t, open, onToggle, onGo }: { t: HelpTask; open: boolean; onToggle: () => void; onGo: (to: string) => void }) {
  return (
    <li className="rounded-lg border border-slate-200 bg-white">
      <button onClick={onToggle} aria-expanded={open} className="flex w-full items-center gap-3 px-3.5 py-2.5 text-left hover:bg-slate-50">
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium text-slate-900">{t.title}</span>
          <span className="block text-xs text-slate-500">Usually done by: {t.who}</span>
        </span>
        <ChevronDown className={cn("h-4 w-4 shrink-0 text-slate-400 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="border-t border-slate-100 px-3.5 pb-3 pt-2">
          <ol className="list-decimal space-y-1 pl-5 text-[0.8125rem] text-slate-700">{t.steps.map((s) => <li key={s}>{s}</li>)}</ol>
          {t.to && <Button size="sm" className="mt-3" onClick={() => onGo(t.to!)}>Take me there <ArrowRight /></Button>}
        </div>
      )}
    </li>
  );
}

/** The ? button in the top bar, and the Help panel it opens. */
export default function HelpCenter() {
  const { can } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    const on = (e: Event) => {
      const query = (e as CustomEvent<string>).detail ?? "";
      const exact = TASKS.find((t) => t.id === query);
      setQ(exact ? "" : query); setExpanded(exact?.id ?? null); setOpen(true);
    };
    window.addEventListener("lexora:help", on);
    return () => window.removeEventListener("lexora:help", on);
  }, []);

  const visible = useMemo(() => {
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    return TASKS.filter((t) => allowedFor(t.perm, can))
      .filter((t) => { const hay = `${t.title} ${t.who} ${t.words ?? ""} ${t.steps.join(" ")}`.toLowerCase(); return terms.every((w) => hay.includes(w)); });
  }, [q, can]);
  const go = (to: string) => { setOpen(false); nav(to); };

  return (
    <>
      <button onClick={() => { setQ(""); setExpanded(null); setOpen(true); }} aria-label="Help"
        className="flex items-center gap-1.5 rounded-full px-2.5 py-2 text-sm font-medium text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800">
        <CircleHelp className="h-[1.3rem] w-[1.3rem]" /><span className="hidden xl:inline">Help</span>
      </button>
      <Dialog open={open} onOpenChange={setOpen} size="xl" title="Help · How do I…?"
        description="Type what you want to do, or open a topic below. Every answer has a “Take me there” button.">
        <div className="space-y-5">
          <RoleCard onGo={() => setOpen(false)} />
          <div className="relative">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input value={q} onChange={(e) => { setQ(e.target.value); setExpanded(null); }} autoFocus aria-label="Search help"
              placeholder="For example: upload, approve, concern, renewal, who uploaded…"
              className="h-11 w-full rounded-lg border border-slate-200 bg-slate-50 pl-10 pr-3 text-sm focus:border-primary focus:bg-white focus:outline-none focus:ring-4 focus:ring-primary/10" />
          </div>

          {!q && (
            <section>
              <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500"><Sparkles className="h-3.5 w-3.5" />How a contract moves through Lexora</h3>
              <Journey compact />
            </section>
          )}

          {visible.length === 0 ? (
            <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-600">Nothing matches “{q}”. Try a simpler word, such as <i>upload</i>, <i>approve</i> or <i>renewal</i>. You can also use the search box at the top of every page to find a page or a contract.</p>
          ) : TOPICS.map((topic) => {
            const items = visible.filter((t) => t.topic === topic);
            if (!items.length) return null;
            return (
              <section key={topic}>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{TOPIC_LABEL[topic]}</h3>
                <ul className="grid gap-2 md:grid-cols-2">
                  {items.map((t) => <TaskRow key={t.id} t={t} open={expanded === t.id || (!!q && visible.length <= 2)} onToggle={() => setExpanded((e) => (e === t.id ? null : t.id))} onGo={go} />)}
                </ul>
              </section>
            );
          })}
        </div>
      </Dialog>
    </>
  );
}

/** Shown once per person, the first time they sign in on this browser. */
export function WelcomeCard() {
  const { user } = useAuth();
  const key = user ? `lexora.welcomed.${user.id}` : "";
  const [open, setOpen] = useState(false);
  useEffect(() => { if (key && !localStorage.getItem(key)) setOpen(true); }, [key]);
  const close = () => { localStorage.setItem(key, "1"); setOpen(false); };
  if (!user) return null;
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) close(); }} size="xl" title={`Welcome to Lexora, ${user.full_name.split(" ")[0]}`}
      description="Lexora reads your contracts, points out risks, and moves each contract through review and approval."
      footer={<><Button variant="secondary" onClick={() => { close(); openHelp(); }}>Show me how things work</Button><Button onClick={close}>Got it</Button></>}>
      <div className="space-y-5">
        <RoleCard onGo={close} />
        <section>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">How a contract moves</h3>
          <Journey compact />
        </section>
        <section className="grid gap-3 text-[0.8125rem] text-slate-600 sm:grid-cols-3">
          <p><b className="text-slate-800">Lost?</b> Click <b>Help</b> (the ? at the top) and type what you want to do.</p>
          <p><b className="text-slate-800">Looking for something?</b> Type in the search box at the top: a contract, a company, or a page such as “renewals”.</p>
          <p><b className="text-slate-800">What needs you?</b> The Home page lists it under “Needs your attention”, and the bell shows new alerts.</p>
        </section>
      </div>
    </Dialog>
  );
}
