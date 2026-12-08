import { useQuery } from "@tanstack/react-query";
import { FilePlus2 } from "lucide-react";
import { Card, CardBody } from "@/components/ui";
import { api } from "@/services/api";
import type { DraftRecord } from "@/types";
import { fmtDate } from "@/utils/format";

/** Shown on agreements that were created in the system: which template, which clauses used fallbacks or own wording, and who must approve. */
export function DraftNote({ agreementId }: { agreementId: string }) {
  const q = useQuery({ queryKey: ["agreement-draft", agreementId], queryFn: () => api.get<DraftRecord | null>(`/agreements/${agreementId}/draft`) });
  const r = q.data;
  if (!r) return null;
  const changed = r.sections.filter((s) => s.number && s.choice !== "preferred" && s.choice !== "standard");
  const left = r.sections.filter((s) => !s.number);
  return (
    <Card className="border-indigo-200 bg-indigo-50/40">
      <CardBody className="space-y-1.5 py-3 text-[0.8125rem] text-slate-700">
        <p className="flex items-center gap-1.5 font-medium text-slate-900"><FilePlus2 className="h-4 w-4 text-primary" />
          Created in the system from the {r.template_title} template{r.created_by ? ` by ${r.created_by}` : ""} on {fmtDate(r.created_at)}</p>
        {r.approvers.length ? <p>Needs approval from <b className="text-amber-800">{r.approvers.join(", ")}</b>: {r.approvals_needed.map((a) => a.reason).join("; ")}.</p>
          : <p>Uses only preferred and standard wording.</p>}
        {(changed.length > 0 || left.length > 0) && <p className="text-xs text-slate-500">
          {changed.map((s) => `${s.number}. ${s.heading} (${s.choice === "custom" ? "own wording" : s.choice.replace("fallback:", "fallback ").replace(/\d+$/, (n) => String(Number(n) + 1))})`).join(" · ")}
          {left.length > 0 && `${changed.length ? " · " : ""}Left out: ${left.map((s) => s.heading).join(", ")}`}</p>}
      </CardBody>
    </Card>
  );
}
