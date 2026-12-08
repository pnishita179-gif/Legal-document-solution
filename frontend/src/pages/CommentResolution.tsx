import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, FileDown, MessageSquareText } from "lucide-react";
import { Button, Card, EmptyState, PageHeader, Select } from "@/components/ui";
import ResolutionTable from "@/components/common/ResolutionTable";
import { AgreementPicker } from "@/components/common/AgreementPicker";
import { api, downloadFile } from "@/services/api";
import { useAgreementOptions } from "@/hooks";
import { useAuth } from "@/services/auth";
import type { AgreementDetail } from "@/types";

export default function CommentResolution() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const { data: options } = useAgreementOptions();
  const agreementId = params.get("agreement") ?? options?.find((a) => (a.open_comments ?? 0) > 0)?.id ?? "";
  const ag = useQuery({ queryKey: ["agreement", agreementId], enabled: !!agreementId, queryFn: () => api.get<AgreementDetail>(`/agreements/${agreementId}`) });
  const versionId = params.get("version") ?? ag.data?.current_version_id ?? undefined;
  const set = (k: string, v: string) => { const n = new URLSearchParams(params); n.set(k, v); if (k === "agreement") n.delete("version"); setParams(n); };
  return (
    <div className="mx-auto max-w-[1600px] p-4 sm:p-6">
      <PageHeader title="Comment check" description="When the other side sends a new version, did they actually make the changes our reviewers asked for? Each comment is checked against the newer text, with the evidence shown. A person confirms the final answer."
        actions={agreementId && <>
          <Button variant="secondary" onClick={() => downloadFile(`/reports/resolution?agreement_id=${agreementId}&format=pdf`, "resolution.pdf")}><FileDown /> Resolution report</Button>
          <Button variant="secondary" onClick={() => nav(`/agreements/${agreementId}?tab=resolution`)}><ExternalLink /> Open workspace</Button></>} />
      <Card className="mb-4 p-3"><div className="grid gap-2 md:grid-cols-3">
        <AgreementPicker value={agreementId} onChange={(id) => set("agreement", id)}
          detail={(a) => `${a.agreement_code} · v${a.current_version}${a.open_comments ? ` · ${a.open_comments} open` : ""}`} />
        <Select value={versionId ?? ""} onChange={(e) => set("version", e.target.value)} aria-label="Evaluated version" disabled={!ag.data}>
          {[...(ag.data?.versions ?? [])].reverse().map((v) => <option key={v.id} value={v.id}>Evaluate against v{v.version_number}{v.id === ag.data?.current_version_id ? " (latest)" : ""}</option>)}</Select>
      </div></Card>
      {agreementId ? <ResolutionTable agreementId={agreementId} versionId={versionId} canOverride={can("resolutions.override")} onLocate={() => nav(`/agreements/${agreementId}?tab=resolution`)} />
        : <Card><EmptyState icon={<MessageSquareText className="h-6 w-6" />} title="Select an agreement" description="Agreements with Word comments or comments added here appear here." /></Card>}
    </div>
  );
}
