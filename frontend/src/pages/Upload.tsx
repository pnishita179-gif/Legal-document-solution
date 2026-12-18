import { useEffect, useState, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink, FileUp, RefreshCw, XCircle } from "lucide-react";
import { toast } from "sonner";
import { Button, Card, CardBody, CardHeader, Checkbox, Field, FileDropzone, Input, PageHeader, Progress, Select, Textarea } from "@/components/ui";
import { BrandPicker, TypeOptions } from "@/components/common/pharma";
import { StatusBadge } from "@/components/common/domain";
import { api } from "@/services/api";
import { AgreementPicker } from "@/components/common/AgreementPicker";
import { useDepartments, useSystemStatus, useTaxonomy, useUsers } from "@/hooks";
import { useAuth } from "@/services/auth";
import type { Agreement, ContractRequest, Job, Version } from "@/types";
import { titleCase } from "@/utils/format";

const schema = z.object({
  mode: z.enum(["new", "revision"]),
  agreement_id: z.string().optional(),
  title: z.string().max(255).optional(),
  agreement_type: z.string().min(1),
  department_id: z.string().optional(),
  counterparty: z.string().max(255).optional(),
  assigned_reviewer_id: z.string().optional(),
  review_deadline: z.string().optional(),
  description: z.string().max(4000).optional(),
  tags: z.string().optional(),
  change_note: z.string().optional(),
  therapy_area: z.string().optional(),
  plant: z.string().optional(),
  counterparty_role: z.string().optional(),
  is_signed_copy: z.boolean().optional(),
}).refine((v) => v.mode === "new" || !!v.agreement_id, { message: "Select the agreement this revision belongs to", path: ["agreement_id"] });
type Form = z.infer<typeof schema>;

const STAGES = ["queued", "extracting", "ocr_processing", "analyzing", "completed"];

function JobRow({ item, job, onRetry }: { item: { agreement: Agreement; version: Version }; job?: Job; onRetry: () => void }) {
  const nav = useNavigate();
  const status = job?.status ?? "queued";
  return (
    <li className="px-5 py-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">{item.agreement.title} <span className="text-slate-400">· v{item.version.version_number}</span></p>
          <p className="text-xs text-slate-500">{item.version.file_name} · {titleCase(job?.stage ?? "queued")}</p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={status} />
          {status === "failed" && <Button size="sm" variant="secondary" onClick={onRetry}><RefreshCw /> Retry</Button>}
          {status === "completed" && <Button size="sm" onClick={() => nav(`/agreements/${item.agreement.id}`)}><ExternalLink /> Open</Button>}
        </div>
      </div>
      <Progress className="mt-3" value={job?.progress ?? 0} tone={status === "failed" ? "bg-risk-high" : status === "completed" ? "bg-risk-low" : "bg-primary"} />
      <div className="mt-2 flex flex-wrap gap-3 text-[0.6875rem] text-slate-500">
        {STAGES.map((s) => {
          const reached = job?.stage_log?.some((l) => (l.status ?? l.stage) === s || l.stage === s) || (s === "completed" && status === "completed");
          return <span key={s} className={reached ? "font-medium text-slate-800" : ""}>{reached ? "●" : "○"} {titleCase(s)}</span>;
        })}
      </div>
      {job?.error && <p className="mt-2 flex items-start gap-1.5 rounded bg-red-50 px-2 py-1.5 text-xs text-red-700"><XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />{job.error}</p>}
    </li>
  );
}

export default function UploadPage() {
  const [params] = useSearchParams();
  const { user } = useAuth();
  const qc = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [uploaded, setUploaded] = useState<{ agreement: Agreement; version: Version; job: Job }[]>([]);
  const { data: depts } = useDepartments();
  const { data: tax } = useTaxonomy();
  const [brands, setBrands] = useState<string[]>([]);
  const { data: reviewers } = useUsers("Legal Reviewer");
  const { data: sys } = useSystemStatus();
  const { register, handleSubmit, watch, setValue, formState: { errors, isSubmitting } } = useForm<Form>({
    resolver: zodResolver(schema),
    defaultValues: { mode: params.get("agreement") ? "revision" : "new", agreement_id: params.get("agreement") ?? "", agreement_type: "Other", department_id: user?.department_id ?? "", is_signed_copy: params.get("signed") === "1" },
  });
  const mode = watch("mode");
  // Coming from an accepted contract request: fill in what the business owner already gave and link the upload to it.
  const requestId = params.get("request");
  const req = useQuery({ queryKey: ["contract-request", requestId], enabled: !!requestId, queryFn: () => api.get<ContractRequest>(`/contract-requests/${requestId}`) });
  useEffect(() => {
    const r = req.data;
    if (!r) return;
    setValue("mode", "new"); setValue("title", r.title); setValue("agreement_type", r.contract_type); setValue("counterparty", r.counterparty);
    setValue("description", r.purpose); if (r.department_id) setValue("department_id", r.department_id);
  }, [req.data, setValue]);
  const linkRequest = !!req.data && req.data.status === "accepted" && mode === "new";
  const jobs = useQueries({
    queries: uploaded.map((u) => ({
      queryKey: ["job", u.job.id], queryFn: () => api.get<Job>(`/processing/jobs/${u.job.id}`),
      refetchInterval: (q: { state: { data?: Job } }) => (["completed", "failed"].includes(q.state.data?.status ?? "") ? false : 1200),
    })),
  });

  const onSubmit = handleSubmit(async (v) => {
    if (!files.length) { toast.error("Select at least one file"); return; }
    if (v.mode === "revision" && files.length > 1) { toast.error("Upload one file per revised version"); return; }
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    const fields: (keyof Form)[] = v.mode === "revision" ? ["agreement_id", "change_note", "is_signed_copy"] :
      ["title", "agreement_type", "department_id", "counterparty", "assigned_reviewer_id", "review_deadline", "description", "tags",
        "therapy_area", "plant", "counterparty_role"];
    fields.forEach((k) => { const val = v[k]; if (val) fd.append(k, String(val)); });
    if (v.mode === "new" && brands.length) fd.append("brands", brands.join(","));
    if (linkRequest) {
      if (files.length > 1) { toast.error("Upload one contract for the request"); return; }
      fd.append("request_id", req.data!.id);
    }
    try {
      const r = await api.upload<{ items: { agreement: Agreement; version: Version; job: Job }[] }>("/documents/upload", fd);
      setUploaded((u) => [...r.items, ...u]);
      setFiles([]);
      setBrands([]);
      toast.success(`${r.items.length} document(s) uploaded — processing started`);
      qc.invalidateQueries({ queryKey: ["agreements"] });
      if (linkRequest) { qc.invalidateQueries({ queryKey: ["contract-requests"] }); qc.invalidateQueries({ queryKey: ["contract-request"] }); }
    } catch (e) { toast.error((e as Error).message); }
  });

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6">
      <PageHeader title="Upload" description="Add a new contract, or a newer version of one you already have (Word or PDF). The system reads it, flags risks and writes a summary, usually within a minute. The original file is kept unchanged." />
      {linkRequest && <div className="mb-4 rounded-md border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm text-indigo-900">
        Uploading the contract for request <b>{req.data!.request_code}</b> “{req.data!.title}”. The details below come from the request; check them before uploading.</div>}
      {req.data && req.data.status !== "accepted" && <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
        Request {req.data.request_code} is “{req.data.status_label}”, so this upload won't be linked to it.</div>}
      <div className="grid gap-6 lg:grid-cols-5">
        <form onSubmit={onSubmit} className="space-y-6 lg:col-span-3" noValidate>
          <Card><CardHeader title="Document" description={`DOCX, PDF or scanned PDF${sys && !sys.ocr_available ? " (OCR engine not installed on this server — scanned PDFs will fail with a clear message)" : ""}`} />
            <CardBody className="space-y-4">
              <div className="flex gap-2">
                <label className={`flex flex-1 cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm ${mode === "new" ? "border-primary bg-primary-soft" : ""}`}><input type="radio" value="new" {...register("mode")} /> New agreement</label>
                <label className={`flex flex-1 cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm ${mode === "revision" ? "border-primary bg-primary-soft" : ""}`}><input type="radio" value="revision" {...register("mode")} /> Revised version of existing agreement</label>
              </div>
              <FileDropzone files={files} onFiles={setFiles} multiple={mode === "new"} maxMb={sys?.max_upload_mb ?? 25} />
            </CardBody>
          </Card>
          <Card>
            <CardHeader title={mode === "new" ? "Agreement details" : "Revision details"}
              description={mode === "new" ? "Only Document type is required. Leave the rest blank and the system fills in what it can." : "Pick the contract, and the new file becomes its next version."} />
            {mode === "revision" ? (
              <div className="divide-y divide-slate-100">
                <FormSection n={1} title="Which contract" note="Search by name or ID">
                  <div className="sm:col-span-2"><Field label="Contract" required error={errors.agreement_id?.message}>
                    <AgreementPicker value={watch("agreement_id") ?? ""} onChange={(id) => setValue("agreement_id", id, { shouldValidate: true })}
                      detail={(a) => `${a.agreement_code} · v${a.current_version}`} /></Field></div>
                </FormSection>
                <FormSection n={2} title="What changed" note="Optional. A short note for reviewers">
                  <div className="sm:col-span-2"><Field label="Change note"><Textarea rows={3} {...register("change_note")} placeholder="e.g. Vendor mark-up received 20 Feb" /></Field></div>
                  <div className="sm:col-span-2 rounded-lg border bg-slate-50 p-3">
                    <Checkbox {...register("is_signed_copy")} label={<span className="font-medium">This is the signed copy</span>} />
                    <p className="mt-1 pl-6 text-xs text-slate-500">The system compares it word by word with the version Legal approved and tells you if anything changed. It doesn't send the contract back into review.</p>
                  </div>
                </FormSection>
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                <FormSection n={1} title="Basics" note="What the contract is and who it's with">
                  <div className="sm:col-span-2"><Field label="Agreement title" hint="Leave blank to use the file name"><Input {...register("title")} placeholder="e.g. Cold-chain logistics for the West region" /></Field></div>
                  <Field label="Document type" required hint="Leave on automatic and the system detects it"><Select {...register("agreement_type")}><TypeOptions autoLabel="Detect automatically" /></Select></Field>
                  <Field label="Counterparty" hint="The other company in the contract"><Input {...register("counterparty")} placeholder="e.g. Sunrise Fine Chemicals" /></Field>
                </FormSection>
                <FormSection n={2} title="Team & review" note="Optional. Legal can assign a reviewer later" cols={3}>
                  <Field label="Department"><Select {...register("department_id")}><option value="">—</option>{depts?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
                  <Field label="Assigned reviewer"><Select {...register("assigned_reviewer_id")}><option value="">Assign later</option>{reviewers?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select></Field>
                  <Field label="Review deadline"><Input type="date" {...register("review_deadline")} /></Field>
                </FormSection>
                <FormSection n={3} title="Auto-filled details" note="Optional. Leave blank and the system fills these from the document" muted>
                  <div className="sm:col-span-2"><Field label="Brand(s)"><BrandPicker value={brands} onChange={setBrands} /></Field></div>
                  <Field label="Therapy area"><Select {...register("therapy_area")}><option value="">Auto (from brand)</option>{tax?.therapy_areas.map((t) => <option key={t}>{t}</option>)}</Select></Field>
                  <Field label="Plant / site"><Select {...register("plant")}><option value="">Auto (from document)</option>{tax?.plants.map((t) => <option key={t}>{t}</option>)}</Select></Field>
                  <Field label="Counterparty role"><Select {...register("counterparty_role")}><option value="">Auto (from type)</option>{tax?.counterparty_roles.map((t) => <option key={t}>{t}</option>)}</Select></Field>
                  <Field label="Tags" hint="Separate with commas"><Input {...register("tags")} placeholder="priority, renewal" /></Field>
                </FormSection>
                <FormSection n={4} title="Notes" note="Optional">
                  <div className="sm:col-span-2"><Field label="Description"><Textarea rows={3} {...register("description")} placeholder="Anything reviewers should know, e.g. urgent, needed before the plant audit" /></Field></div>
                </FormSection>
              </div>
            )}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-b-2xl border-t bg-slate-50 px-6 py-4">
              <p className="text-xs text-slate-500">{files.length ? `${files.length} file${files.length > 1 ? "s" : ""} ready` : "Add a file above to continue"}</p>
              <Button type="submit" size="lg" loading={isSubmitting}><FileUp /> Upload and analyse</Button>
            </div>
          </Card>
        </form>
        <div className="lg:col-span-2">
          <Card className="sticky top-4"><CardHeader title={uploaded.length ? "Processing" : "What happens next"} description={uploaded.length ? "Live progress of your uploads" : "After you click Upload, usually within a minute"} />
            {uploaded.length === 0 ? <CardBody>
              <ol className="space-y-3">
                {[
                  ["Your file is saved", "The original is kept exactly as uploaded."],
                  ["The text is read", "Scanned PDFs are read with OCR."],
                  ["Details are filled in", "Type, parties, dates, brands and plant."],
                  ["Risks are flagged", "Checked against your legal playbook, with a short summary."],
                  ["The right people are told", "The owner and the assigned reviewer get a notification."],
                ].map(([t, d], i) => (
                  <li key={t} className="flex gap-3">
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xs font-semibold text-primary">{i + 1}</span>
                    <div><p className="text-sm font-medium text-slate-800">{t}</p><p className="text-xs text-slate-500">{d}</p></div>
                  </li>
                ))}
              </ol>
            </CardBody> : (
              <ul className="divide-y">{uploaded.map((u, i) => (
                <JobRow key={u.job.id} item={u} job={jobs[i]?.data ?? u.job} onRetry={async () => {
                  try { await api.post(`/processing/jobs/${u.job.id}/retry`); qc.invalidateQueries({ queryKey: ["job", u.job.id] }); toast.success("Retry queued"); } catch (e) { toast.error((e as Error).message); }
                }} />
              ))}</ul>
            )}
            {jobs.some((j) => j.data?.status === "completed") && <CardBody className="border-t text-xs text-green-700"><CheckCircle2 className="mr-1 inline h-3.5 w-3.5" />Completed analyses notify the owner and assigned reviewer.</CardBody>}
          </Card>
        </div>
      </div>
    </div>
  );
}

function FormSection({ n, title, note, muted, cols = 2, children }: { n: number; title: string; note?: string; muted?: boolean; cols?: 2 | 3; children: ReactNode }) {
  return (
    <section className={muted ? "bg-slate-50/70 px-6 py-5" : "px-6 py-5"}>
      <div className="mb-4 flex items-start gap-3">
        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-white">{n}</span>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          {note && <p className="text-xs text-slate-500">{note}</p>}
        </div>
      </div>
      <div className={cols === 3 ? "grid gap-4 sm:grid-cols-3 sm:pl-9" : "grid gap-4 sm:grid-cols-2 sm:pl-9"}>{children}</div>
    </section>
  );
}
