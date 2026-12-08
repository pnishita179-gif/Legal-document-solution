import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Field, Input, PageHeader } from "@/components/ui";
import { api } from "@/services/api";
import { useAuth } from "@/services/auth";
import { fmtDate, titleCase } from "@/utils/format";
import { NOTIFICATION_TYPES } from "./Notifications";

export default function Profile() {
  const { user, refreshUser, logout } = useAuth();
  const nav = useNavigate();
  const [prefs, setPrefs] = useState<Record<string, { in_app?: boolean; email?: boolean }>>(user?.notification_prefs ?? {});
  const [pw, setPw] = useState({ current: "", next: "" });
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => api.get<{ id: string; created_at: string; expires_at: string; revoked: boolean; user_agent: string; ip_address: string }[]>("/auth/sessions") });
  const get = (t: string, k: "in_app" | "email") => prefs[t]?.[k] ?? (k === "in_app");
  const savePrefs = async () => { await api.put("/auth/me/preferences", { notification_prefs: prefs }); await refreshUser(); toast.success("Preferences saved"); };
  const changePw = async () => {
    try { await api.post("/auth/change-password", { current_password: pw.current, new_password: pw.next }); toast.success("Password changed — sign in again"); await logout(); nav("/login"); }
    catch (e) { toast.error((e as Error).message); }
  };
  return (
    <div className="mx-auto max-w-4xl space-y-4 p-4 sm:p-6">
      <PageHeader title="Profile & preferences" />
      <Card><CardBody className="flex flex-wrap items-center gap-4">
        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-primary-soft text-lg font-semibold text-primary">{user?.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("")}</span>
        <div><p className="font-semibold">{user?.full_name}</p><p className="text-sm text-slate-500">{user?.email} · {user?.department} · {user?.job_title}</p>
          <div className="mt-1 flex gap-1">{user?.roles.map((r) => <Badge key={r} tone="blue">{r}</Badge>)}</div></div>
      </CardBody></Card>
      <Card><CardHeader title="Notification preferences" description="Email delivery requires SMTP to be configured by an administrator." actions={<Button size="sm" onClick={savePrefs}>Save</Button>} />
        <table className="w-full text-sm"><thead><tr className="border-b text-left text-[0.71875rem] uppercase text-slate-500"><th className="px-5 py-2">Event</th><th className="px-5 py-2">In-app</th><th className="px-5 py-2">Email</th></tr></thead>
          <tbody>{NOTIFICATION_TYPES.map((t) => (
            <tr key={t} className="border-b last:border-0"><td className="px-5 py-2">{titleCase(t)}</td>
              {(["in_app", "email"] as const).map((k) => <td key={k} className="px-5 py-2"><input type="checkbox" aria-label={`${t} ${k}`} checked={get(t, k)} onChange={(e) => setPrefs({ ...prefs, [t]: { ...prefs[t], in_app: get(t, "in_app"), email: get(t, "email"), [k]: e.target.checked } })} /></td>)}</tr>))}</tbody></table></Card>
      <Card><CardHeader title="Change password" /><CardBody className="grid gap-3 sm:grid-cols-3">
        <Field label="Current password"><Input type="password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} /></Field>
        <Field label="New password" hint="At least 10 characters"><Input type="password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} /></Field>
        <div className="flex items-end"><Button disabled={pw.next.length < 10 || !pw.current} onClick={changePw}>Update password</Button></div>
      </CardBody></Card>
      <Card><CardHeader title="Sessions" actions={<Button size="sm" variant="outlineDanger" onClick={async () => { await api.post("/auth/logout-all"); await logout(); nav("/login"); }}>Sign out everywhere</Button>} />
        <ul className="divide-y">{sessions.data?.map((s) => <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-2.5 text-[0.8125rem]"><span className="truncate">{s.user_agent || "Unknown device"} · {s.ip_address}</span>
          <span className="text-xs text-slate-500">{fmtDate(s.created_at, true)} {s.revoked ? <Badge>Ended</Badge> : <Badge tone="green">Active</Badge>}</span></li>)}</ul></Card>
    </div>
  );
}
