import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus, ShieldCheck, UserCog } from "lucide-react";
import { toast } from "sonner";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Badge, Button, Card, CardBody, CardHeader, Checkbox, DataTable, Dialog, Field, Input, PageHeader, Pagination, Select, TabPanel, Tabs, type Column } from "@/components/ui";
import { FilterChip, SearchBox } from "@/components/common/FilterChip";
import { api } from "@/services/api";
import { useDebounce, useDepartments } from "@/hooks";
import { useAuth } from "@/services/auth";
import type { Paged, User } from "@/types";
import { relTime } from "@/utils/format";

interface Role { id: string; name: string; description: string; permissions: string[]; user_count: number }
const schema = z.object({ email: z.string().regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, "Valid email required"), full_name: z.string().min(2), password: z.string().min(10, "At least 10 characters"), role: z.string().min(1), department_id: z.string().optional(), job_title: z.string().optional() });

export default function UsersRoles() {
  const { can, user: me } = useAuth();
  const manage = can("users.manage");
  const [tab, setTab] = useState("users");
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const dq = useDebounce(q);
  const { data: depts } = useDepartments();
  const users = useQuery({ queryKey: ["users-admin", dq, role, page], queryFn: () => api.get<Paged<User>>(`/users?q=${encodeURIComponent(dq)}&role=${encodeURIComponent(role)}&page=${page}&page_size=20`) });
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api.get<Role[]>("/roles") });
  const perms = useQuery({ queryKey: ["permissions"], queryFn: () => api.get<{ code: string; description: string }[]>("/permissions") });
  const [create, setCreate] = useState(false);
  const [edit, setEdit] = useState<User | null>(null);
  const [editRoles, setEditRoles] = useState<string[]>([]);
  const [editDept, setEditDept] = useState("");
  const [roleDraft, setRoleDraft] = useState<Role | null>(null);
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), defaultValues: { role: "Department User" } });
  const submitCreate = form.handleSubmit(async (v) => {
    try { await api.post("/users", { ...v, roles: [v.role], department_id: v.department_id || null }); toast.success("User created"); setCreate(false); form.reset(); users.refetch(); }
    catch (e) { toast.error((e as Error).message); }
  });
  const saveUser = async (patch: Record<string, unknown>) => {
    if (!edit) return;
    try { await api.patch(`/users/${edit.id}`, patch); toast.success("User updated"); setEdit(null); users.refetch(); roles.refetch(); } catch (e) { toast.error((e as Error).message); }
  };
  const saveRole = async () => {
    if (!roleDraft) return;
    try { await api.put(`/roles/${roleDraft.id}/permissions`, { permissions: roleDraft.permissions }); toast.success("Permissions updated — affected users must sign in again"); setRoleDraft(null); roles.refetch(); }
    catch (e) { toast.error((e as Error).message); }
  };
  const cols: Column<User>[] = [
    { key: "n", header: "Name", cell: (u) => <div><p className="font-medium">{u.full_name} {u.is_demo && <Badge tone="amber">Demo</Badge>}</p><p className="text-xs text-slate-500">{u.email}</p></div> },
    { key: "r", header: "Roles", cell: (u) => <div className="flex flex-wrap gap-1">{u.roles.map((r) => <Badge key={r} tone="blue">{r}</Badge>)}</div> },
    { key: "d", header: "Department", cell: (u) => u.department ?? "—" },
    { key: "t", header: "Title", cell: (u) => u.job_title || "—" },
    { key: "l", header: "Last login", cell: (u) => <span className="text-xs text-slate-500">{u.last_login_at ? relTime(u.last_login_at) : "—"}</span> },
    { key: "s", header: "Status", cell: (u) => (u.is_active ? <Badge tone="green">Active</Badge> : <Badge>Inactive</Badge>) },
    { key: "a", header: "", cell: (u) => manage && <Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); setEdit(u); setEditRoles(u.roles); setEditDept(u.department_id ?? ""); }}><UserCog /> Manage</Button> },
  ];
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Users & roles" description="Who can sign in and what each role is allowed to do. Permissions are enforced by the server, not just hidden in the screens."
        actions={manage && tab === "users" && <Button onClick={() => setCreate(true)}><Plus /> Add user</Button>} />
      <Tabs value={tab} onValueChange={setTab} tabs={[{ value: "users", label: "Users", count: users.data?.total }, { value: "roles", label: "Roles & permissions", count: roles.data?.length }]}>
        <TabPanel value="users" className="pt-4"><Card>
          <div className="flex flex-wrap items-center gap-2 border-b p-3"><SearchBox className="w-72" placeholder="Search name or email" value={q} onChange={(v) => { setQ(v); setPage(1); }} label="Search users" />
            <FilterChip label="Role" value={role} onChange={(v) => { setRole(v); setPage(1); }} options={(roles.data ?? []).map((r) => ({ value: r.name, label: r.name }))} /></div>
          <DataTable columns={cols} rows={users.data?.items ?? []} loading={users.isLoading} />
          {users.data && <Pagination page={users.data.page} pages={users.data.pages} total={users.data.total} pageSize={users.data.page_size} onPage={setPage} />}
        </Card></TabPanel>
        <TabPanel value="roles" className="pt-4"><div className="grid gap-3 md:grid-cols-2">{roles.data?.map((r) => (
          <Card key={r.id}><CardHeader title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-primary" />{r.name}</span>} description={r.description}
            actions={can("roles.manage") && r.name !== "Super Admin" && <Button size="sm" variant="secondary" onClick={() => setRoleDraft(structuredClone(r))}>Edit permissions</Button>} />
            <CardBody className="space-y-2"><p className="text-xs text-slate-500">{r.user_count} user(s) · {r.permissions.length} permissions</p>
              <div className="flex flex-wrap gap-1">{r.permissions.map((p) => <Badge key={p}>{p}</Badge>)}</div></CardBody></Card>))}</div></TabPanel>
      </Tabs>
      <Dialog open={create} onOpenChange={setCreate} title="Add user" footer={<><Button variant="secondary" onClick={() => setCreate(false)}>Cancel</Button><Button loading={form.formState.isSubmitting} onClick={submitCreate}>Create user</Button></>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Full name" required error={form.formState.errors.full_name?.message}><Input {...form.register("full_name")} /></Field>
          <Field label="Email" required error={form.formState.errors.email?.message}><Input {...form.register("email")} /></Field>
          <Field label="Initial password" required error={form.formState.errors.password?.message}><Input type="password" {...form.register("password")} /></Field>
          <Field label="Role" required><Select {...form.register("role")}>{roles.data?.map((r) => <option key={r.id}>{r.name}</option>)}</Select></Field>
          <Field label="Department"><Select {...form.register("department_id")}><option value="">—</option>{depts?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
          <Field label="Job title"><Input {...form.register("job_title")} /></Field>
        </div>
      </Dialog>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={`Manage ${edit?.full_name}`}
        footer={<>{edit && edit.id !== me?.id && <Button variant={edit.is_active ? "outlineDanger" : "secondary"} onClick={() => saveUser({ is_active: !edit.is_active })}>{edit.is_active ? "Deactivate" : "Reactivate"}</Button>}
          <Button onClick={() => saveUser({ roles: editRoles, department_id: editDept || null })} disabled={!editRoles.length}>Save</Button></>}>
        <div className="space-y-3"><p className="text-xs font-semibold uppercase text-slate-500">Roles</p>
          <div className="grid gap-2 sm:grid-cols-2">{roles.data?.map((r) => <Checkbox key={r.id} label={r.name} checked={editRoles.includes(r.name)} onChange={(e) => setEditRoles(e.target.checked ? [...editRoles, r.name] : editRoles.filter((x) => x !== r.name))} />)}</div>
          <Field label="Department"><Select value={editDept} onChange={(e) => setEditDept(e.target.value)}><option value="">—</option>{depts?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
          <p className="text-xs text-slate-500">Role changes revoke the user's active sessions.</p></div>
      </Dialog>
      <Dialog open={!!roleDraft} onOpenChange={(o) => !o && setRoleDraft(null)} title={`Permissions — ${roleDraft?.name}`} size="lg" footer={<Button onClick={saveRole}>Save permissions</Button>}>
        <div className="grid gap-2 sm:grid-cols-2">{perms.data?.map((p) => (
          <Checkbox key={p.code} label={<span><span className="font-mono text-xs">{p.code}</span><span className="block text-xs text-slate-500">{p.description}</span></span>}
            checked={!!roleDraft?.permissions.includes(p.code)} onChange={(e) => roleDraft && setRoleDraft({ ...roleDraft, permissions: e.target.checked ? [...roleDraft.permissions, p.code] : roleDraft.permissions.filter((x) => x !== p.code) })} />))}</div>
      </Dialog>
    </div>
  );
}
