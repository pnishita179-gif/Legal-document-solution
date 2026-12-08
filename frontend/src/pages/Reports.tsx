import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Eye, FileDown, FileSpreadsheet } from "lucide-react";
import { toast } from "sonner";
import { Button, Card, CardBody, CardHeader, Dialog, Field, Input, PageHeader } from "@/components/ui";
import { api, downloadFile } from "@/services/api";
import { AgreementPicker } from "@/components/common/AgreementPicker";

interface Report { title: string; subtitle: string; disclaimer: string; sections: { heading: string; paragraphs: string[]; table: { columns: string[]; rows: unknown[][] } | null }[] }

export default function Reports() {
  const types = useQuery({ queryKey: ["report-types"], queryFn: () => api.get<{ agreement: { key: string; title: string }[]; portfolio: { key: string; title: string }[] }>("/reports") });
  const [agreementId, setAgreementId] = useState("");
  const [days, setDays] = useState(90);
  const [preview, setPreview] = useState<Report | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const path = (k: string, portfolio: boolean) => `/reports/${k}?${portfolio ? `days=${days}` : `agreement_id=${agreementId}`}`;
  const act = async (k: string, portfolio: boolean, format: "json" | "pdf" | "xlsx") => {
    if (!portfolio && !agreementId) return toast.error("Select an agreement first");
    setBusy(`${k}-${format}`);
    try {
      if (format === "json") setPreview(await api.get<Report>(path(k, portfolio)));
      else await downloadFile(`${path(k, portfolio)}&format=${format}`, `${k}.${format}`);
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(null); }
  };
  const Row = ({ k, title, portfolio }: { k: string; title: string; portfolio: boolean }) => (
    <li className="flex flex-wrap items-center justify-between gap-2 px-5 py-3"><span className="text-sm font-medium">{title}</span>
      <span className="flex gap-1"><Button size="sm" variant="ghost" loading={busy === `${k}-json`} onClick={() => act(k, portfolio, "json")}><Eye /> Preview</Button>
        <Button size="sm" variant="secondary" loading={busy === `${k}-pdf`} onClick={() => act(k, portfolio, "pdf")}><FileDown /> PDF</Button>
        <Button size="sm" variant="secondary" loading={busy === `${k}-xlsx`} onClick={() => act(k, portfolio, "xlsx")}><FileSpreadsheet /> Excel</Button></span></li>);
  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-6">
      <PageHeader title="Reports" description="Download a report for one contract, or for all contracts, as PDF or Excel. Anything produced by the AI is labelled and shows where it came from." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardHeader title="Agreement reports" /><CardBody className="border-b"><Field label="Agreement"><AgreementPicker value={agreementId} onChange={setAgreementId} /></Field></CardBody>
          <ul className="divide-y">{types.data?.agreement.map((t) => <Row key={t.key} k={t.key} title={t.title} portfolio={false} />)}</ul></Card>
        <Card className="h-fit"><CardHeader title="Portfolio reports" /><CardBody className="border-b"><Field label="Expiry horizon (days)"><Input type="number" min={1} max={730} value={days} onChange={(e) => setDays(Number(e.target.value))} /></Field></CardBody>
          <ul className="divide-y">{types.data?.portfolio.map((t) => <Row key={t.key} k={t.key} title={t.title} portfolio />)}</ul></Card>
      </div>
      <Dialog open={!!preview} onOpenChange={(o) => !o && setPreview(null)} title={preview?.title ?? ""} description={preview?.subtitle} size="xl">
        <p className="mb-3 rounded bg-amber-50 p-2 text-xs text-amber-900">{preview?.disclaimer}</p>
        {preview?.sections.map((s, i) => (
          <section key={i} className="mb-5"><h3 className="mb-2 text-sm font-semibold">{s.heading}</h3>{s.paragraphs.map((p, j) => <p key={j} className="mb-1 text-[0.8125rem] text-slate-700">{p}</p>)}
            {s.table && (s.table.rows.length === 0 ? <p className="text-xs italic text-slate-400">No records.</p> : (
              <div className="overflow-x-auto"><table className="w-full text-xs"><thead><tr className="bg-slate-800 text-left text-white">{s.table.columns.map((c) => <th key={c} className="px-2 py-1.5 font-medium">{c}</th>)}</tr></thead>
                <tbody>{s.table.rows.map((r, j) => <tr key={j} className="border-b align-top">{r.map((c, k) => <td key={k} className="px-2 py-1.5">{String(c ?? "—")}</td>)}</tr>)}</tbody></table></div>))}</section>))}
      </Dialog>
    </div>
  );
}
