import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell, Bot, CalendarDays, ChevronDown, ChevronLeft, ChevronRight, ClipboardCheck, ClipboardList, FilePlus2, FileStack, FlaskConical, FolderOpen, Inbox, LayoutDashboard, Library, ListChecks,
  LogOut, Menu as MenuIcon, PieChart, Scale, Search, Settings, ShieldCheck, Upload, UserCircle, X,
} from "lucide-react";
import { Badge, Button, Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger, Popover, Tooltip } from "@/components/ui";
import { RiskBadge } from "@/components/common/domain";
import { useAuth } from "@/services/auth";
import { api } from "@/services/api";
import { useDebounce, useSystemStatus } from "@/hooks";
import { allowed, SECTIONS, type SectionTab } from "@/routes/sections";
import type { Agreement, Notification, Paged } from "@/types";
import HelpCenter, { WelcomeCard } from "@/components/help/HelpCenter";
import { PAGE_HINTS } from "@/components/help/content";
import { cn, relTime } from "@/utils/format";

interface NavItem { to: string; label: string; icon: ReactNode; perm?: string; show?: (can: (p: string) => boolean) => boolean; children?: SectionTab[] }
const NAV: { section: string; items: NavItem[] }[] = [
  { section: "Daily work", items: [
    { to: "/", label: "Home", icon: <LayoutDashboard /> },
    { to: "/requests", label: "Contract requests", icon: <ClipboardList /> },
    { to: "/agreements", label: "Agreements", icon: <FileStack /> },
    { to: "/repository", label: "Repository", icon: <FolderOpen /> },
    { to: "/upload", label: "Upload", icon: <Upload />, perm: "agreements.create" },
    { to: "/create", label: "Create document", icon: <FilePlus2 />, perm: "agreements.create" },
    { to: "/tasks", label: "My tasks", icon: <Inbox />, children: SECTIONS.tasks.tabs },
    { to: "/assistant", label: "AI Assistant", icon: <Bot />, perm: "assistant.use" },
  ] },
  { section: "Review & insight", items: [
    { to: "/review", label: "Review tools", icon: <ShieldCheck />, children: SECTIONS.review.tabs },
    { to: "/tracker", label: "Tracker", icon: <ListChecks />, children: SECTIONS.tracker.tabs },
    { to: "/calendar", label: "Calendar", icon: <CalendarDays /> },
    { to: "/reports", label: "Reports", icon: <PieChart />, perm: "reports.read" },
  ] },
  { section: "Setup", items: [
    { to: "/library", label: "Library", icon: <Library />, children: SECTIONS.library.tabs },
    { to: "/settings", label: "Settings", icon: <Settings />, show: (can) => SECTIONS.settings.tabs.some((t) => allowed(t, can)), children: SECTIONS.settings.tabs },
  ] },
];

const LABELS: Record<string, string> = Object.fromEntries([
  ...NAV.flatMap((s) => s.items.map((i) => [i.to, i.label])),
  ...Object.values(SECTIONS).flatMap((s) => s.tabs.map((t) => [t.path, t.label])),
]);

function Breadcrumbs() {
  const { pathname } = useLocation();
  const parts = pathname.split("/").filter(Boolean);
  const crumbs: { to: string; label: string }[] = [{ to: "/", label: "Home" }];
  let acc = "";
  for (const p of parts) {
    acc += `/${p}`;
    const fallback = p.replace(/-/g, " ");
    const label = LABELS[acc] ?? (acc.startsWith("/agreements/") ? "Contract" : fallback.charAt(0).toUpperCase() + fallback.slice(1));
    crumbs.push({ to: acc, label });
  }
  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1.5 text-sm text-slate-500 md:flex">
      {crumbs.map((c, i) => (
        <span key={c.to} className="flex min-w-0 items-center gap-1.5">
          {i > 0 && <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-300" />}
          {i === crumbs.length - 1 ? <span className="truncate font-medium text-slate-800">{c.label}</span>
            : <Link to={c.to} className="truncate hover:text-slate-800">{c.label}</Link>}
        </span>
      ))}
    </nav>
  );
}

/** Every page a user can open, with everyday words people may type to find it. */
const PAGES: { to: string; label: string; where: string; words: string; perm?: string | string[] }[] = [
  ...NAV.flatMap((s) => s.items.filter((i) => !i.children).map((i) => ({ to: i.to, label: i.label, where: s.section, words: "", perm: i.perm }))),
  ...Object.values(SECTIONS).flatMap((sec) => (sec.tabs as SectionTab[]).map((t) => ({ to: t.path, label: t.label, where: sec.label, words: "", perm: t.perm }))),
];
const WORDS: Record<string, string> = {
  "/review/compare": "compare comparison versions version diff difference redline changes v1 v2 v3 revised",
  "/review/compare-contracts": "compare contracts agreements side by side across two different summary summaries clauses benchmark",
  "/review/clause-across": "clause across all contracts repository liability payment termination indemnity governing law every agreement",
  "/tracker/objections": "objection objections disagree concern finance compliance blocked",
  "/tracker/comments": "open comments pending unresolved",
  "/tracker/obligations": "obligation obligations deliverable deliverables payment report owner due task",
  "/tracker/renewals": "renewal renewals renew amendment expiry expiring extend notice",
  "/library/clauses": "clause bank clauses standard wording fallback library playbook",
  "/library/templates": "template templates standard draft format",
  "/library/knowledge": "policy policies guidance knowledge rules sop",
  "/library/checklists": "checklist required mandatory missing clauses",
  "/library/brands": "brand brands product trademark",
  "/review/risks": "risk risks high red flags issues",
  "/review/comments": "comment comments word reviewer verify verification resolution blockers",
  "/review/processing": "processing ai status progress analysis",
  "/tasks/approvals": "approve approval approvals pending sign off",
  "/tasks/reviews": "my reviews assigned",
  "/upload": "upload import add new file docx pdf",
  "/create": "create new draft generate write",
  "/assistant": "ask chat ai assistant question",
  "/calendar": "calendar expiry renewal deadline dates notice",
  "/reports": "report reports analytics export",
  "/repository": "repository folders files signed executed",
  "/agreements": "agreements contracts list all",
  "/settings/audit": "audit log history who did",
  "/settings/users": "users roles people permissions access",
  "/settings/risk-rules": "risk rules scoring configuration",
  "/settings/workflow": "workflow approval chain approvers",
};
for (const p of PAGES) p.words = `${p.label} ${p.where} ${WORDS[p.to] ?? ""}`.toLowerCase();

function GlobalSearch() {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const dq = useDebounce(q, 250);
  const nav = useNavigate();
  const { data } = useQuery({
    queryKey: ["search", dq], enabled: dq.length >= 2,
    queryFn: () => api.get<{ agreements: Agreement[]; clauses: { id: string; title: string; category: string }[]; knowledge: { id: string; title: string; doc_type: string }[] }>(`/search?q=${encodeURIComponent(dq)}`),
  });
  const { can } = useAuth();
  const go = (to: string) => { setOpen(false); setQ(""); nav(to); };
  const terms = dq.toLowerCase().split(/\s+/).filter(Boolean);
  const pages = PAGES.filter((p) => (!p.perm || [p.perm].flat().some(can)) && terms.length > 0 && terms.every((t) => p.words.includes(t))).slice(0, 4);
  return (
    <Popover open={open && dq.length >= 2} onOpenChange={setOpen} align="start" keepFocus
      trigger={
        <div className="relative w-full max-w-xl">
          <Search className="pointer-events-none absolute left-4 top-1/2 h-[1.1rem] w-[1.1rem] -translate-y-1/2 text-slate-400" />
          <input value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} aria-label="Global search"
            placeholder="Search contracts, clauses, or a feature (e.g. compare)…" className="h-11 w-full rounded-full border border-slate-200 bg-slate-50 pl-11 pr-4 text-[0.9375rem] transition-colors placeholder:text-slate-400 hover:border-slate-300 focus:border-primary focus:bg-white focus:outline-none focus:ring-4 focus:ring-primary/10" />
        </div>
      }>
      <div className="w-[min(28rem,90vw)] p-2">
        {pages.length > 0 && <p className="px-2 pt-1 text-[0.6875rem] font-semibold uppercase text-slate-400">Pages</p>}
        {pages.map((p) => (
          <button key={p.to} onClick={() => go(p.to)} className="flex w-full items-center justify-between gap-2 rounded px-2 py-1.5 text-left text-sm hover:bg-slate-50">
            <span className="font-medium text-slate-800">{p.label}</span><span className="text-xs text-slate-400">{p.where}</span>
          </button>
        ))}
        {!data ? <p className="p-3 text-sm text-slate-500">Searching…</p> : (
          <>
            {pages.length + data.agreements.length + data.clauses.length + data.knowledge.length === 0 && <p className="p-3 text-sm text-slate-500">No results for “{dq}”.</p>}
            {data.agreements.length > 0 && <p className="px-2 pt-1 text-[0.6875rem] font-semibold uppercase text-slate-400">Agreements</p>}
            {data.agreements.map((a) => (
              <button key={a.id} onClick={() => go(`/agreements/${a.id}`)} className="flex w-full items-center justify-between gap-2 rounded px-2 py-1.5 text-left text-sm hover:bg-slate-50">
                <span className="truncate">{a.title} <span className="text-xs text-slate-400">{a.agreement_code}</span></span><RiskBadge level={a.risk_level} />
              </button>
            ))}
            {data.clauses.length > 0 && <p className="px-2 pt-2 text-[0.6875rem] font-semibold uppercase text-slate-400">Clause library</p>}
            {data.clauses.map((c) => <button key={c.id} onClick={() => go(`/library/clauses?q=${encodeURIComponent(c.title)}`)} className="block w-full rounded px-2 py-1.5 text-left text-sm hover:bg-slate-50">{c.title}</button>)}
            {data.knowledge.length > 0 && <p className="px-2 pt-2 text-[0.6875rem] font-semibold uppercase text-slate-400">Knowledge base</p>}
            {data.knowledge.map((k) => <button key={k.id} onClick={() => go(`/library/knowledge?doc=${k.id}`)} className="block w-full rounded px-2 py-1.5 text-left text-sm hover:bg-slate-50">{k.title}</button>)}
          </>
        )}
      </div>
    </Popover>
  );
}

function NotificationBell() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["notifications", "bell"], queryFn: () => api.get<Paged<Notification> & { unread_count: number }>("/notifications?page_size=8"), refetchInterval: 30_000 });
  const [open, setOpen] = useState(false);
  const read = async (n: Notification) => {
    if (!n.is_read) await api.post(`/notifications/${n.id}/read`);
    qc.invalidateQueries({ queryKey: ["notifications"] });
    setOpen(false);
    if (n.link) nav(n.link);
  };
  return (
    <Popover open={open} onOpenChange={setOpen} trigger={
      <button className="relative rounded-full p-2.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800" aria-label="Notifications">
        <Bell className="h-[1.3rem] w-[1.3rem]" />
        {!!data?.unread_count && <span className="absolute right-1 top-1 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-risk-high px-1 text-[0.625rem] font-bold text-white ring-2 ring-white">{data.unread_count > 99 ? "99+" : data.unread_count}</span>}
      </button>}>
      <div className="w-[min(24rem,92vw)]">
        <div className="flex items-center justify-between border-b px-4 py-3">
          <p className="text-sm font-semibold">Notifications</p>
          <Button variant="link" size="sm" onClick={async () => { await api.post("/notifications/read-all"); qc.invalidateQueries({ queryKey: ["notifications"] }); }}>Mark all read</Button>
        </div>
        <ul className="max-h-96 divide-y overflow-y-auto">
          {data?.items.length === 0 && <li className="p-6 text-center text-sm text-slate-500">You're all caught up.</li>}
          {data?.items.map((n) => (
            <li key={n.id}>
              <button onClick={() => read(n)} className={cn("flex w-full gap-3 px-4 py-3 text-left hover:bg-slate-50", !n.is_read && "bg-primary-soft/50")}>
                <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", n.is_read ? "bg-transparent" : "bg-primary")} />
                <span className="min-w-0">
                  <span className="block text-sm font-medium text-slate-800">{n.title}</span>
                  {n.message && <span className="line-clamp-2 block text-xs text-slate-500">{n.message}</span>}
                  <span className="mt-0.5 block text-[0.6875rem] text-slate-400">{relTime(n.created_at)}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
        <div className="border-t p-2"><Button variant="ghost" size="sm" className="w-full" onClick={() => { setOpen(false); nav("/tasks/notifications"); }}>View all notifications</Button></div>
      </div>
    </Popover>
  );
}

export default function AppLayout() {
  const { user, logout, can } = useAuth();
  const { data: sys } = useSystemStatus();
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("lexora.sidebar") === "1");
  const [mobile, setMobile] = useState(false);
  const { pathname } = useLocation();
  const [closedGroups, setClosedGroups] = useState<string[]>(() => JSON.parse(localStorage.getItem("lexora.navClosed") ?? '["/settings"]'));
  const toggleGroup = (to: string) => setClosedGroups((g) => { const n = g.includes(to) ? g.filter((x) => x !== to) : [...g, to]; localStorage.setItem("lexora.navClosed", JSON.stringify(n)); return n; });
  const nav = useNavigate();
  const toggle = () => { setCollapsed((c) => { localStorage.setItem("lexora.sidebar", c ? "0" : "1"); return !c; }); };

  const sidebar = (isMobile: boolean) => (
    <aside className={cn("flex h-full flex-col bg-sidebar-gradient text-slate-300 transition-[width] duration-200", isMobile ? "w-72" : collapsed ? "w-[4.75rem]" : "w-[17.5rem]")}>
      <div className="flex h-[4.5rem] items-center gap-3 border-b border-white/[0.06] px-5">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-gold-gradient"><Scale className="h-[1.3rem] w-[1.3rem] text-white" /></div>
        {(!collapsed || isMobile) && <div><p className="text-[1.0625rem] font-semibold leading-tight text-white">Legal Document</p><p className="text-[0.6875rem] font-medium uppercase tracking-[0.12em] text-slate-400">Intelligence Solution</p></div>}
        {isMobile && <button className="ml-auto p-1 text-slate-400" onClick={() => setMobile(false)} aria-label="Close menu"><X className="h-5 w-5" /></button>}
      </div>
      <nav className="flex-1 overflow-y-auto px-3.5 py-5">
        {NAV.map((s) => {
          const items = s.items.filter((i) => (!i.perm || can(i.perm)) && (!i.show || i.show(can)));
          if (!items.length) return null;
          return (
            <div key={s.section} className="mb-5">
              {(!collapsed || isMobile) ? <p className="mb-2.5 px-3 text-[0.6875rem] font-bold uppercase tracking-[0.16em] text-sidebar-muted/70">{s.section}</p> : <div className="mx-2 mb-3 h-px bg-white/[0.06]" />}
              {items.map((i) => {
                const link = (
                  <NavLink key={i.to} to={i.to} end={i.to === "/"} onClick={() => setMobile(false)} title={collapsed && !isMobile ? undefined : PAGE_HINTS[i.to]}
                    className={({ isActive }) => cn("relative mb-0.5 flex items-center gap-3.5 rounded-xl px-3.5 py-2.5 text-[0.9375rem] font-medium transition-all [&_svg]:size-[1.25rem] [&_svg]:shrink-0",
                      isActive ? "bg-sidebar-active text-white before:absolute before:-left-3.5 before:top-2.5 before:bottom-2.5 before:w-[3px] before:rounded-r-full before:bg-gold [&_svg]:text-gold" : "text-slate-400 hover:bg-white/[0.05] hover:text-white", collapsed && !isMobile && "justify-center px-0")}>
                    {i.icon}{(!collapsed || isMobile) && <span className="truncate">{i.label}</span>}
                  </NavLink>
                );
                if (collapsed && !isMobile) return <Tooltip key={i.to} content={<><b>{i.label}</b>{PAGE_HINTS[i.to] && <span className="mt-0.5 block font-normal opacity-80">{PAGE_HINTS[i.to]}</span>}</>}>{link}</Tooltip>;
                const kids = (i.children ?? []).filter((t) => allowed(t, can));
                if (!kids.length) return link;
                const open = !closedGroups.includes(i.to) || pathname.startsWith(i.to + "/");
                return (
                  <div key={i.to}>
                    <div className="relative">
                      {link}
                      <button onClick={() => toggleGroup(i.to)} aria-label={`${open ? "Hide" : "Show"} ${i.label} pages`}
                        className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-500 hover:bg-white/10 hover:text-white">
                        <ChevronDown className={cn("h-4 w-4 transition-transform", !open && "-rotate-90")} />
                      </button>
                    </div>
                    {open && (
                      <div className="mb-2 ml-[1.55rem] mt-1 space-y-0.5 border-l border-white/[0.12] pl-3">
                        {kids.map((t) => (
                          <NavLink key={t.path} to={t.path} onClick={() => setMobile(false)} title={PAGE_HINTS[t.path]}
                            className={({ isActive }) => cn(
                              "relative flex items-center rounded-lg px-3 py-[0.45rem] text-[0.875rem] transition-colors",
                              "before:absolute before:-left-[13px] before:top-1.5 before:bottom-1.5 before:w-[2px] before:rounded-full",
                              isActive ? "bg-white/[0.08] font-medium text-white before:bg-gold" : "text-slate-400 hover:bg-white/[0.04] hover:text-white before:bg-transparent")}>
                            <span className="truncate">{t.label}</span>
                          </NavLink>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          );
        })}
      </nav>
      {!isMobile && (
        <button onClick={toggle} className="flex items-center gap-2 border-t border-white/[0.06] px-6 py-4 text-sm font-medium text-sidebar-muted transition-colors hover:text-white" aria-label="Toggle sidebar">
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <><ChevronLeft className="h-4 w-4" /> Collapse</>}
        </button>
      )}
    </aside>
  );

  return (
    <div className="flex h-full">
      <div className="hidden lg:block">{sidebar(false)}</div>
      {mobile && <div className="fixed inset-0 z-40 flex lg:hidden"><div className="h-full">{sidebar(true)}</div><div className="flex-1 bg-slate-900/40" onClick={() => setMobile(false)} /></div>}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-[4.5rem] shrink-0 items-center gap-3 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur sm:px-8">
          <button className="rounded-md p-2 text-slate-500 hover:bg-slate-100 lg:hidden" onClick={() => setMobile(true)} aria-label="Open menu"><MenuIcon className="h-5 w-5" /></button>
          <Breadcrumbs />
          <div className="flex flex-1 justify-center px-2"><GlobalSearch /></div>
          {sys?.ai_mode === "demo" && (
            <Tooltip content="IBM watsonx.ai is not connected, so AI summaries and answers use simpler built-in logic. Reading documents, comparing versions and risk rules work normally.">
              <span><Badge tone="amber" dot={false} className="hidden sm:inline-flex"><FlaskConical className="h-3 w-3" /> AI demo mode</Badge></span>
            </Tooltip>
          )}
          {can("agreements.create") && <Button onClick={() => nav("/upload")} className="hidden sm:inline-flex"><Upload /> Upload</Button>}
          <HelpCenter />
          <NotificationBell />
          <Menu>
            <MenuTrigger asChild>
              <button className="flex items-center gap-2.5 rounded-full border border-transparent p-1 pr-3 transition-colors hover:border-slate-200 hover:bg-slate-50" aria-label="User menu">
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-brand-gradient text-sm font-bold text-white shadow-sm ring-2 ring-white">
                  {user?.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("")}
                </span>
                <span className="hidden text-left xl:block"><span className="block text-sm font-semibold leading-tight text-slate-800">{user?.full_name}</span><span className="block text-xs text-slate-500">{user?.roles[0]}</span></span>
              </button>
            </MenuTrigger>
            <MenuContent>
              <MenuLabel>{user?.email}</MenuLabel>
              <MenuItem onSelect={() => nav("/profile")}><UserCircle /> Profile & preferences</MenuItem>
              <MenuItem onSelect={() => nav("/tasks/reviews")}><ClipboardCheck /> My tasks</MenuItem>
              <MenuSeparator />
              <MenuItem danger onSelect={async () => { await logout(); nav("/login"); }}><LogOut /> Sign out</MenuItem>
            </MenuContent>
          </Menu>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto"><Outlet /></main>
        <WelcomeCard />
      </div>
    </div>
  );
}
