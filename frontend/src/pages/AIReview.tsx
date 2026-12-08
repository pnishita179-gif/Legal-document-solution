import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bot, FileSearch, RefreshCw } from "lucide-react";
import { Button, Card, CardBody, CardHeader, DataTable, EmptyState, PageHeader, Progress, type Column } from "@/components/ui";
import { ModeBadge, RiskBadge, StatusBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { useAction, useSystemStatus } from "@/hooks";
import type { Agreement, Job, Paged } from "@/types";
import { relTime, titleCase } from "@/utils/format";

export default function AIReview() {
  const nav = useNavigate();
  const { data: sys } = useSystemStatus();
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: () => api.get<Job[]>("/processing/jobs"), refetchInterval: (q) => (q.state.data?.some((j) => !["completed", "failed"].includes(j.status)) ? 2000 : false) });
  const recent = useQuery({ queryKey: ["agreements", "ai-review"], queryFn: () => api.get<Paged<Agreement>>("/agreements?page_size=50&sort=updated_at&order=desc") });
  const retry = useAction((id: string) => api.post(`/processing/jobs/${id}/retry`), { success: "Retry queued", invalidate: [["jobs"]] });
  const cols: Column<Agreement>[] = [
    { key: "t", header: "Agreement", cell: (a) => <div><p className="font-medium">{a.title}</p><p className="text-xs text-slate-500">{a.agreement_code} · v{a.current_version}</p></div> },
    { key: "r", header: "Risk score", cell: (a) => <RiskBadge level={a.risk_level} score={a.risk_score} /> },
    { key: "s", header: "Stage", cell: (a) => <StatusBadge status={a.status} label={a.status_label} /> },
    { key: "c", header: "Open comments", cell: (a) => a.open_comments ?? 0 },
    { key: "o", header: "", cell: (a) => <div className="flex gap-1">
      <Button size="sm" variant="secondary" onClick={(e) => { e.stopPropagation(); nav(`/agreements/${a.id}?tab=summary`); }}>Summary</Button>
      <Button size="sm" variant="secondary" onClick={(e) => { e.stopPropagation(); nav(`/agreements/${a.id}?tab=risks`); }}>Risks</Button></div> },
  ];
  return (
    <div className="mx-auto max-w-[1400px] p-4 sm:p-6">
      <PageHeader title="Processing status" description="Every uploaded document is read, checked for risks and summarised automatically. Here you can see what is still being processed and retry anything that failed."
        badge={<ModeBadge mode={sys?.ai_mode === "watsonx" ? "watsonx" : "demo"} />} />
      <div className="mb-6 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2"><CardHeader title="Processing jobs" description="Uploaded → queued → extracting → OCR → analysing → completed / failed" />
          <ul className="max-h-96 divide-y overflow-y-auto">
            {jobs.data?.length === 0 && <EmptyState title="No jobs yet" />}
            {jobs.data?.map((j) => (
              <li key={j.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                <div className="min-w-0 flex-1"><button className="truncate text-left text-sm font-medium hover:text-primary" onClick={() => nav(`/agreements/${j.agreement_id}`)}>{j.agreement_title} · v{j.version_number}</button>
                  <p className="text-xs text-slate-500">{j.file_name} · {titleCase(j.stage)} · {relTime(j.created_at)}{j.attempts > 1 && ` · attempt ${j.attempts}`}</p>
                  {j.error && <p className="text-xs text-red-700">{j.error}</p>}</div>
                <Progress value={j.progress} className="w-32" tone={j.status === "failed" ? "bg-risk-high" : j.status === "completed" ? "bg-risk-low" : "bg-primary"} />
                <StatusBadge status={j.status} />
                {j.status === "failed" && <Button size="sm" variant="secondary" onClick={() => retry.mutate(j.id)}><RefreshCw /> Retry</Button>}
              </li>))}
          </ul></Card>
        <Card><CardHeader title="AI configuration" /><CardBody className="space-y-2 text-sm">
          <p className="flex justify-between"><span className="text-slate-500">Mode</span><ModeBadge mode={sys?.ai_mode === "watsonx" ? "watsonx" : "demo"} /></p>
          <p className="flex justify-between"><span className="text-slate-500">Model</span><span className="truncate pl-2">{sys?.watsonx_configured ? sys.watsonx_model : "—"}</span></p>
          <p className="flex justify-between"><span className="text-slate-500">Embeddings</span><span className="truncate pl-2 text-right">{sys?.embedding_model}</span></p>
          <p className="flex justify-between"><span className="text-slate-500">Document search</span><span>{sys?.search_backend}</span></p>
          <p className="flex justify-between"><span className="text-slate-500">OCR</span><span>{sys?.ocr_available ? "Tesseract available" : "Not installed"}</span></p>
          {sys?.ai_mode !== "watsonx" && <p className="rounded-md bg-amber-50 p-2 text-xs text-amber-900">watsonx.ai is not connected (set WATSONX_API_KEY and WATSONX_PROJECT_ID in .env). Reading documents, comparing versions, risk rules and comment checks still work.</p>}
          <Button variant="secondary" className="w-full" onClick={() => nav("/assistant")}><Bot /> Ask the AI assistant</Button>
        </CardBody></Card>
      </div>
      <Card><CardHeader title="Reviewed agreements" />
        <DataTable columns={cols} rows={recent.data?.items ?? []} loading={recent.isLoading} onRowClick={(a) => nav(`/agreements/${a.id}`)}
          empty={<EmptyState icon={<FileSearch className="h-6 w-6" />} title="Nothing analysed yet" />} /></Card>
    </div>
  );
}
