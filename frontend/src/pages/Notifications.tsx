import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck, Settings } from "lucide-react";
import { Badge, Button, Card, EmptyState, PageHeader, Pagination } from "@/components/ui";
import { FilterChip, Segmented } from "@/components/common/FilterChip";
import { api } from "@/services/api";
import type { Notification, Paged } from "@/types";
import { cn, fmtDate, titleCase } from "@/utils/format";

export const NOTIFICATION_TYPES = ["processing_complete", "processing_failed", "review_assignment", "new_comment", "high_risk", "unresolved_comments", "revised_upload", "signed_copy_check",
  "approval_request", "approval_decision", "review_deadline", "review_overdue", "contract_expiry", "renewal_deadline", "objection", "obligation_due"];

export default function Notifications() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const [unread, setUnread] = useState(false);
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const q = useQuery({ queryKey: ["notifications", unread, type, page], queryFn: () => api.get<Paged<Notification> & { unread_count: number }>(`/notifications?unread=${unread}&type=${type}&page=${page}&page_size=20`) });
  const toggle = async (n: Notification) => { await api.post(`/notifications/${n.id}/read?read=${!n.is_read}`); qc.invalidateQueries({ queryKey: ["notifications"] }); };
  return (
    <div className="mx-auto max-w-4xl p-4 sm:p-6">
      <PageHeader title="Notifications" description={`${q.data?.unread_count ?? 0} unread`} actions={<>
        <Button variant="secondary" onClick={() => nav("/profile")}><Settings /> Preferences</Button>
        <Button variant="secondary" onClick={async () => { await api.post("/notifications/read-all"); qc.invalidateQueries({ queryKey: ["notifications"] }); }}><CheckCheck /> Mark all read</Button></>} />
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b p-3">
          <Segmented label="Read state" value={unread ? "unread" : "all"} onChange={(v) => { setUnread(v === "unread"); setPage(1); }} options={[["all", "All"], ["unread", "Unread"]]} />
          <FilterChip label="Type" value={type} onChange={(v) => { setType(v); setPage(1); }} options={NOTIFICATION_TYPES.map((t) => ({ value: t, label: titleCase(t) }))} />
        </div>
        <ul className="divide-y">{q.data?.items.length === 0 && <EmptyState icon={<Bell className="h-6 w-6" />} title="No notifications" />}
          {q.data?.items.map((n) => (
            <li key={n.id} className={cn("flex items-start gap-3 px-5 py-3", !n.is_read && "bg-primary-soft/40")}>
              <span className={cn("mt-2 h-2 w-2 shrink-0 rounded-full", n.is_read ? "bg-slate-200" : "bg-primary")} />
              <button className="min-w-0 flex-1 text-left" onClick={async () => { if (!n.is_read) await toggle(n); if (n.link) nav(n.link); }}>
                <p className="text-sm font-medium">{n.title}</p>{n.message && <p className="text-[0.8125rem] text-slate-600">{n.message}</p>}
                <p className="mt-0.5 flex items-center gap-2 text-[0.6875rem] text-slate-400"><Badge>{titleCase(n.type)}</Badge>{fmtDate(n.created_at, true)}</p></button>
              <Button size="sm" variant="ghost" onClick={() => toggle(n)}>{n.is_read ? "Mark unread" : "Mark read"}</Button>
            </li>))}</ul>
        {q.data && <Pagination page={q.data.page} pages={q.data.pages} total={q.data.total} pageSize={q.data.page_size} onPage={setPage} />}
      </Card>
    </div>
  );
}
