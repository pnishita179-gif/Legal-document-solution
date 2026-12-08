import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ArrowRight, BookOpen, Check, FilePlus2, Loader2, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Checkbox, EmptyState, ErrorState, Field, Input, PageHeader, Select, Skeleton, Textarea } from "@/components/ui";
import { BrandPicker } from "@/components/common/pharma";
import { api } from "@/services/api";
import { useUsers } from "@/hooks";
import type { Agreement, DraftChoice, DraftField, DraftPreview, DraftSection, DraftTemplate } from "@/types";

type Answers = Record<string, unknown>;
const STEPS = ["Template", "Details", "Clauses", "Create"] as const;

function useDebounced<T>(value: T, ms = 400): T {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}

function defaults(t: DraftTemplate): Answers {
  return Object.fromEntries(t.fields.map((f) => [f.key, f.default ?? (f.kind === "bool" ? false : f.kind === "brands" ? [] : "")]));
}

function Stepper({ step, onStep, maxStep }: { step: number; onStep: (n: number) => void; maxStep: number }) {
  return (
    <ol className="mb-5 flex flex-wrap items-center gap-2 text-sm">
      {STEPS.map((s, i) => (
        <li key={s} className="flex items-center gap-2">
          <button type="button" disabled={i > maxStep} onClick={() => onStep(i)}
            className={`flex items-center gap-2 rounded-full border px-3 py-1 ${i === step ? "border-primary bg-primary-soft font-semibold text-primary" : i < step ? "text-slate-700" : "text-slate-400"}`}>
            <span className={`grid h-5 w-5 place-items-center rounded-full text-[0.6875rem] ${i < step ? "bg-primary text-white" : "border"}`}>{i < step ? <Check className="h-3 w-3" /> : i + 1}</span>{s}
          </button>
          {i < STEPS.length - 1 && <span className="text-slate-300">—</span>}
        </li>))}
    </ol>
  );
}

function FieldInput({ f, value, onChange, error }: { f: DraftField; value: unknown; onChange: (v: unknown) => void; error?: string }) {
  const id = `f-${f.key}`;
  if (f.kind === "bool") return (
    <div className="sm:col-span-2 rounded-md border bg-slate-50 p-3">
      <Checkbox id={id} checked={!!value} onChange={(e) => onChange(e.target.checked)} label={<span className="font-medium">{f.label}</span>} />
      {f.help && <p className="mt-1 pl-6 text-xs text-slate-500">{f.help}</p>}
    </div>);
  const wide = f.kind === "textarea" || f.kind === "brands";
  return (
    <div className={wide ? "sm:col-span-2" : ""}>
      <Field label={f.label} required={f.required} hint={f.help || undefined} error={error} htmlFor={id}>
        {f.kind === "textarea" ? <Textarea id={id} rows={2} value={String(value ?? "")} placeholder={f.placeholder} onChange={(e) => onChange(e.target.value)} />
          : f.kind === "select" ? <Select id={id} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>{f.options?.map((o) => <option key={o}>{o}</option>)}</Select>
            : f.kind === "brands" ? <BrandPicker id={id} value={(value as string[]) ?? []} onChange={onChange} />
              : <Input id={id} type={f.kind === "date" ? "date" : f.kind === "number" || f.kind === "money" ? "number" : "text"} min={f.kind === "number" || f.kind === "money" ? 0 : undefined}
                  step="any" value={String(value ?? "")} placeholder={f.placeholder} onChange={(e) => onChange(e.target.value)} />}
      </Field>
    </div>);
}

function SectionCard({ s, choice, onChoice }: { s: DraftSection; choice?: DraftChoice; onChoice: (c: DraftChoice) => void }) {
  const [showGuide, setShowGuide] = useState(false);
  const pick = choice?.option || s.choice;
  const options = [...s.options.map((o) => ({ key: o.key, label: o.label, approver: o.approver })),
    ...(s.source === "bank" ? [{ key: "custom", label: "Own wording", approver: "Head of Legal" }] : []),
    ...(!s.required && (s.source === "bank" || s.options.length) ? [{ key: "omit", label: "Leave out", approver: s.expected ? "Head of Legal" : null }] : [])];
  const omitted = pick === "omit";
  return (
    <Card className={s.problem ? "border-rose-300" : ""}>
      <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5">
        <span className={`text-sm font-semibold ${omitted ? "text-slate-400 line-through" : "text-slate-900"}`}>{s.number ? `${s.number}. ` : ""}{s.heading}</span>
        {s.source === "bank" ? <Badge tone="blue">Clause bank</Badge> : <Badge>Standard wording</Badge>}
        {s.bank_clause?.source === "starter" && <Badge tone="purple">Starter</Badge>}
        {s.reason !== "Always in this template" && <Badge tone="amber">{s.reason}</Badge>}
        {s.approver && <span className="ml-auto text-xs text-amber-800">Needs approval: <b>{s.approver}</b></span>}
      </div>
      <CardBody className="space-y-2.5 py-3">
        {options.length > 1 && <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={`Wording for ${s.heading}`}>
          {options.map((o) => (
            <button key={o.key} type="button" role="radio" aria-checked={pick === o.key} onClick={() => onChoice({ option: o.key, text: o.key === "custom" ? (choice?.text || s.text) : undefined })}
              className={`rounded-full border px-2.5 py-0.5 text-xs ${pick === o.key ? "border-primary bg-primary-soft font-medium text-primary" : "text-slate-600 hover:bg-slate-50"}`}>
              {o.label}{o.approver && o.key !== "preferred" ? <span className="text-slate-400"> · {o.approver}</span> : null}
            </button>))}
        </div>}
        {!omitted && <div className="space-y-1.5 text-[0.8125rem] leading-relaxed text-slate-700">
          {s.intro.map((p, i) => <p key={i} className="text-slate-500">{p}</p>)}
          {pick === "custom"
            ? <Textarea rows={4} value={choice?.text ?? s.custom_text} onChange={(e) => onChoice({ option: "custom", text: e.target.value })} aria-label={`Own wording for ${s.heading}`} />
            : s.text && <p className={s.source === "bank" ? "rounded-md border-l-2 border-primary/40 bg-slate-50 px-3 py-2" : ""}>{s.text}</p>}
          {s.options.find((o) => o.key === pick)?.note && <p className="text-xs text-slate-500">Note: {s.options.find((o) => o.key === pick)?.note}</p>}
        </div>}
        {omitted && <p className="text-xs text-slate-500">This section will not be in the draft.{s.expected ? " The clause bank expects it for this contract type, so the Head of Legal must approve." : ""}</p>}
        {s.problem && <p className="flex items-start gap-1.5 rounded-md bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700"><ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />{s.problem}</p>}
        {s.bank_clause?.guidance && <div>
          <button type="button" className="flex items-center gap-1 text-xs text-primary" onClick={() => setShowGuide(!showGuide)} aria-expanded={showGuide}><BookOpen className="h-3.5 w-3.5" />{showGuide ? "Hide" : "Show"} guidance</button>
          {showGuide && <div className="mt-1.5 space-y-1 rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-600">
            <p>{s.bank_clause.guidance}</p>
            {s.bank_clause.red_lines.length > 0 && <p className="text-rose-700">Red lines: {s.bank_clause.red_lines.map((r) => r.position).join("; ")}</p>}
          </div>}
        </div>}
      </CardBody>
    </Card>
  );
}

function Approvals({ d }: { d: DraftPreview }) {
  const problems = d.sections.filter((s) => s.problem).length;
  return (
    <Card>
      <CardHeader title="Approvals" description="Who must approve this draft before it is sent." />
      <CardBody className="space-y-2 text-sm">
        {d.approvals.length === 0 ? <p className="flex items-center gap-1.5 text-emerald-700"><Check className="h-4 w-4" /> Only preferred and standard wording. No extra approval needed.</p>
          : <ul className="space-y-1.5">{d.approvals.map((a, i) => <li key={i} className="text-[0.8125rem]"><b className="text-amber-800">{a.approver}</b><span className="text-slate-500"> — {a.reason}</span></li>)}</ul>}
        {problems > 0 && <p className="flex items-center gap-1.5 rounded-md bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700"><AlertTriangle className="h-3.5 w-3.5" />{problems} section{problems > 1 ? "s" : ""} need attention.</p>}
        <p className="border-t pt-2 text-xs text-slate-500">{d.sections.filter((s) => s.number).length} sections · {d.sections.filter((s) => s.source === "bank" && s.number).length} from the clause bank</p>
      </CardBody>
    </Card>
  );
}

export default function CreateDocument() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const tpls = useQuery({ queryKey: ["drafting-templates"], queryFn: () => api.get<DraftTemplate[]>("/drafting/templates") });
  const { data: reviewers } = useUsers("Legal Reviewer");
  const [step, setStep] = useState(0);
  const [maxStep, setMaxStep] = useState(0);
  const [tpl, setTpl] = useState<DraftTemplate | null>(null);
  const [answers, setAnswers] = useState<Answers>({});
  const [choices, setChoices] = useState<Record<string, DraftChoice>>({});
  const [showErrors, setShowErrors] = useState(false);
  const [title, setTitle] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [deadline, setDeadline] = useState("");
  const [busy, setBusy] = useState(false);

  const payload = useMemo(() => tpl ? { template_key: tpl.key, answers, choices } : null, [tpl, answers, choices]);
  const debounced = useDebounced(payload);
  const pv = useQuery({
    queryKey: ["drafting-preview", debounced], enabled: !!debounced,
    queryFn: () => api.post<DraftPreview>("/drafting/preview", debounced), placeholderData: keepPreviousData,
  });
  const d = pv.data;
  const stale = payload !== debounced || pv.isFetching;

  const go = (n: number) => { setStep(n); setMaxStep((m) => Math.max(m, n)); window.scrollTo({ top: 0 }); };
  const choose = (t: DraftTemplate) => {
    if (tpl?.key !== t.key) { setAnswers(defaults(t)); setChoices({}); setTitle(""); setShowErrors(false); setMaxStep(1); }
    setTpl(t); go(1);
  };
  const toClauses = () => {
    setShowErrors(true);
    if (stale) { toast.message("Checking your answers…"); return; }
    if (d && Object.keys(d.errors).length) { toast.error("Some answers are missing or not valid"); return; }
    go(2);
  };
  const generate = async () => {
    if (!payload) return;
    setBusy(true);
    try {
      const r = await api.post<{ agreement: Agreement; approvers: string[] }>("/drafting/generate", {
        ...payload, title: title.trim() || d?.title_suggestion, assigned_reviewer_id: reviewer || null, review_deadline: deadline || null });
      toast.success("Draft created. The system is reading it now.");
      qc.invalidateQueries({ queryKey: ["agreements"] });
      nav(`/agreements/${r.agreement.id}`);
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6">
      <PageHeader title="Create document" description="Answer a short form and the system writes the first draft from the clause bank, as a Word file that goes straight into review." />
      <Stepper step={step} onStep={go} maxStep={maxStep} />

      {step === 0 && (tpls.isLoading ? <Skeleton className="h-40" /> : tpls.isError ? <ErrorState error={tpls.error} onRetry={() => tpls.refetch()} /> :
        <div className="grid gap-4 sm:grid-cols-2">
          {tpls.data?.map((t) => (
            <button key={t.key} type="button" onClick={() => choose(t)}
              className={`rounded-lg border bg-white p-4 text-left shadow-sm transition hover:border-primary hover:shadow ${tpl?.key === t.key ? "border-primary ring-1 ring-primary" : ""}`}>
              <div className="flex items-center gap-2"><FilePlus2 className="h-4 w-4 text-primary" /><span className="font-semibold text-slate-900">{t.title}</span></div>
              <p className="mt-1.5 text-[0.8125rem] text-slate-600">{t.description}</p>
              <p className="mt-2 text-xs text-slate-400">{t.sections.length} sections · {t.sections.filter((s) => s.bank).length} from the clause bank · {t.sections.filter((s) => s.conditional).length} added by your answers</p>
            </button>))}
        </div>)}

      {step === 1 && tpl && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2"><CardHeader title={`${tpl.title}: details`} description="These answers fill the contract and decide which clauses go in." />
            <CardBody className="grid gap-4 sm:grid-cols-2">
              {tpl.fields.map((f) => <FieldInput key={f.key} f={f} value={answers[f.key]} error={showErrors ? d?.errors[f.key] : undefined}
                onChange={(v) => setAnswers((a) => ({ ...a, [f.key]: v }))} />)}
            </CardBody>
          </Card>
          <div className="space-y-4">
            <Card><CardHeader title="Sections that depend on your answers" />
              <CardBody className="space-y-1.5 text-[0.8125rem]">
                {tpl.sections.filter((s) => s.conditional).map((s) => {
                  const on = d?.sections.some((x) => x.key === s.key);
                  return <p key={s.key} className={on ? "text-slate-800" : "text-slate-400"}>{on ? "✓" : "○"} {s.heading}</p>;
                })}
                {!tpl.sections.some((s) => s.conditional) && <p className="text-slate-500">None in this template.</p>}
              </CardBody>
            </Card>
            <div className="flex justify-between">
              <Button variant="secondary" onClick={() => go(0)}><ArrowLeft /> Template</Button>
              <Button onClick={toClauses}>Choose clauses <ArrowRight /></Button>
            </div>
          </div>
        </div>)}

      {step === 2 && tpl && (!d ? <Skeleton className="h-60" /> :
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            <p className="text-sm text-slate-600">Each clause starts on the Company's preferred wording. Pick a fallback only if the other side has asked for it; fallbacks and your own wording need approval.</p>
            {d.sections.map((s) => <SectionCard key={s.key} s={s} choice={choices[s.key]} onChoice={(c) => setChoices((x) => ({ ...x, [s.key]: c }))} />)}
          </div>
          <div className="space-y-4 lg:sticky lg:top-4 lg:self-start">
            <Approvals d={d} />
            {stale && <p className="flex items-center gap-1.5 text-xs text-slate-500"><Loader2 className="h-3.5 w-3.5 animate-spin" /> Updating…</p>}
            <div className="flex justify-between">
              <Button variant="secondary" onClick={() => go(1)}><ArrowLeft /> Details</Button>
              <Button disabled={stale || !d.ready} onClick={() => { setTitle((t) => t || d.title_suggestion); go(3); }}>Review <ArrowRight /></Button>
            </div>
          </div>
        </div>)}

      {step === 3 && tpl && d && (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2"><CardHeader title="Create the draft" description="The system writes a Word file, files it as a new agreement and starts the normal review." />
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2"><Field label="Agreement title" htmlFor="d-title"><Input id="d-title" value={title} onChange={(e) => setTitle(e.target.value)} /></Field></div>
              <Field label="Legal reviewer" hint="Optional" htmlFor="d-rev">
                <Select id="d-rev" value={reviewer} onChange={(e) => setReviewer(e.target.value)}><option value="">Assign later</option>{reviewers?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select></Field>
              <Field label="Review deadline" hint="Optional" htmlFor="d-dl"><Input id="d-dl" type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} /></Field>
              <div className="sm:col-span-2 rounded-md border bg-slate-50 p-3 text-[0.8125rem] text-slate-600">
                <p><b>{d.sections.filter((s) => s.number).length} sections</b> for {String(d.answers.counterparty_name ?? "")}. The Word file has the clause bank ID hidden in each clause heading, so later checks can match clauses exactly.</p>
                <p className="mt-1">After it is created, open <b>Risks → Clause bank check</b> to confirm every clause shows Preferred or Fallback.</p>
              </div>
            </CardBody>
          </Card>
          <div className="space-y-4">
            <Approvals d={d} />
            <div className="flex justify-between">
              <Button variant="secondary" onClick={() => go(2)}><ArrowLeft /> Clauses</Button>
              <Button loading={busy} disabled={!d.ready || stale} onClick={generate}><FilePlus2 /> Create draft</Button>
            </div>
          </div>
        </div>)}

      {step > 0 && !tpl && <EmptyState title="Choose a template first" action={<Button onClick={() => go(0)}>Choose template</Button>} />}
    </div>
  );
}
