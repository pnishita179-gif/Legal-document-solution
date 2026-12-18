import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import * as pdfjs from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { Eye, EyeOff, FileText, Maximize2, MessageSquarePlus, Minimize2, ZoomIn, ZoomOut } from "lucide-react";
import { Badge, Button, Checkbox, Dialog, EmptyState, Skeleton, Textarea, Tooltip } from "@/components/ui";
import { api, fetchBinary } from "@/services/api";
import { useAction } from "@/hooks";
import type { Block, DocContent } from "@/types";
import { cn } from "@/utils/format";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

function PdfCanvas({ versionId, zoom }: { versionId: string; zoom: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [err, setErr] = useState<string | null>(null);
  const { data } = useQuery({ queryKey: ["pdf", versionId], queryFn: () => fetchBinary(`/documents/${versionId}/file`), staleTime: Infinity });
  useEffect(() => {
    if (!data || !ref.current) return;
    let cancelled = false;
    const host = ref.current;
    host.innerHTML = "";
    pdfjs.getDocument({ data: data.slice(0) }).promise.then(async (doc) => {
      for (let i = 1; i <= doc.numPages && !cancelled; i++) {
        const page = await doc.getPage(i);
        const vp = page.getViewport({ scale: 1.3 * zoom });
        const canvas = document.createElement("canvas");
        canvas.width = vp.width; canvas.height = vp.height;
        canvas.className = "mx-auto mb-4 rounded border bg-white shadow-sm";
        canvas.id = `pdf-page-${i}`;
        host.appendChild(canvas);
        await page.render({ canvasContext: canvas.getContext("2d")!, viewport: vp }).promise;
      }
    }).catch((e) => setErr(String(e?.message ?? e)));
    return () => { cancelled = true; };
  }, [data, zoom]);
  if (err) return <p className="p-4 text-sm text-red-700">Unable to render PDF: {err}</p>;
  if (!data) return <Skeleton className="mx-auto h-[600px] w-[480px]" />;
  return <div ref={ref} />;
}

function Paragraph({ b, focus, risk, comments, showChanges, search, onComment, canComment }: {
  b: Block; focus: boolean; risk?: string; comments: { id: string; author: string }[]; showChanges: boolean; search: string;
  onComment: (b: Block) => void; canComment: boolean;
}) {
  const highlight = (t: string) => {
    if (!search || search.length < 2) return t;
    const parts = t.split(new RegExp(`(${search.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi"));
    return parts.map((p, i) => (p.toLowerCase() === search.toLowerCase() ? <mark key={i} className="rounded bg-yellow-200">{p}</mark> : p));
  };
  const isHeading = (b.style ?? "").toLowerCase().startsWith("heading") || b.style === "Title";
  const segs = b.segments && b.segments.length ? b.segments : [{ t: b.text, k: "normal" as const, rev: [], c: [] }];
  return (
    <div id={`para-${b.id}`} data-para={b.id}
      className={cn("doc-paragraph group relative", focus && "is-target", risk && `risk-anchor-${risk}`, isHeading && "mt-4 font-semibold text-slate-900", b.style === "Title" && "text-center text-lg")}>
      {segs.map((s, i) => {
        if (!showChanges && (s.k === "del" || s.k === "move_from" || s.k === "ins_del")) return null;
        const cls = showChanges ? (s.k === "ins" || s.k === "move_to" ? "ins" : s.k === "del" || s.k === "move_from" || s.k === "ins_del" ? "del" : "") : "";
        return <span key={i} className={cn(cls, s.c.length > 0 && "comment-anchor")} title={s.c.length ? `${s.c.length} comment(s)` : undefined}>{highlight(s.t)}</span>;
      })}
      {(comments.length > 0 || canComment) && (
        <span className="absolute -right-1 top-1 flex translate-x-full items-center gap-1 pl-2">
          {comments.length > 0 && <Tooltip content={comments.map((c) => c.author).join(", ")}><span><Badge tone="amber">{comments.length}</Badge></span></Tooltip>}
          {canComment && <button onClick={() => onComment(b)} className="invisible rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-primary group-hover:visible" aria-label="Comment on paragraph"><MessageSquarePlus className="h-3.5 w-3.5" /></button>}
        </span>
      )}
    </div>
  );
}

export default function DocumentViewer({ versionId, focusIds, canComment, search }: { versionId: string; focusIds: string[]; canComment: boolean; search: string }) {
  const { data, isLoading } = useQuery({ queryKey: ["content", versionId], queryFn: () => api.get<DocContent>(`/documents/${versionId}/content`) });
  const [zoom, setZoom] = useState(1);
  const [full, setFull] = useState(false);
  const [showChanges, setShowChanges] = useState(true);
  const [pdfMode, setPdfMode] = useState<"render" | "text">("render");
  const [commentFor, setCommentFor] = useState<Block | null>(null);
  const [text, setText] = useState("");
  const [objection, setObjection] = useState(false);
  const add = useAction((v: { text: string; paragraph_ids: string[]; referenced_text: string; is_objection: boolean }) => api.post(`/documents/${versionId}/comments`, v),
    { success: () => (objection ? "Objection raised. Legal has been told." : "Comment added"), invalidate: [["comments"], ["content"], ["resolutions"], ["objections"], ["agreement"], ["tracker-comments"]], onSuccess: () => { setCommentFor(null); setText(""); setObjection(false); } });

  const riskByPara = useMemo(() => {
    const m: Record<string, string> = {};
    const rank = { High: 3, Medium: 2, Low: 1 } as Record<string, number>;
    data?.risk_anchors.forEach((r) => r.paragraph_ids.slice(1, 3).forEach((p) => { if (!m[p] || rank[r.severity] > rank[m[p]]) m[p] = r.severity; }));
    return m;
  }, [data]);
  const commentsByPara = useMemo(() => {
    const m: Record<string, { id: string; author: string }[]> = {};
    data?.comment_anchors.forEach((c) => c.paragraph_ids.forEach((p) => (m[p] ??= []).push({ id: c.id, author: c.author })));
    return m;
  }, [data]);

  useEffect(() => {
    if (!focusIds.length) return;
    const t = setTimeout(() => document.getElementById(`para-${focusIds[0]}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 150);
    return () => clearTimeout(t);
  }, [focusIds, data]);

  if (isLoading) return <div className="space-y-2 p-6">{Array.from({ length: 12 }).map((_, i) => <Skeleton key={i} className="h-5" />)}</div>;
  if (!data?.content) return <EmptyState title="No extracted content" description="This version has not been processed yet or processing failed." />;
  const isPdf = data.content.format === "pdf";
  const blocks = data.content.blocks;

  // group consecutive table paragraphs into a grid
  const rendered: JSX.Element[] = [];
  for (let i = 0; i < blocks.length; i++) {
    const b = blocks[i];
    if (b.in_table && b.table) {
      const tid = b.table.table;
      const cells: Block[] = [];
      while (i < blocks.length && blocks[i].table?.table === tid) cells.push(blocks[i++]);
      i--;
      const rows: Record<number, Record<number, Block[]>> = {};
      cells.forEach((c) => { ((rows[c.table!.row] ??= {})[c.table!.col] ??= []).push(c); });
      rendered.push(
        <table key={tid + i} className="my-3 w-full border-collapse text-sm"><tbody>
          {Object.entries(rows).map(([r, cols]) => (
            <tr key={r}>{Object.entries(cols).map(([c, ps]) => (
              <td key={c} className="border px-2 py-1 align-top">{ps.map((p) => (
                <Paragraph key={p.id} b={p} focus={focusIds.includes(p.id)} risk={riskByPara[p.id]} comments={commentsByPara[p.id] ?? []} showChanges={showChanges}
                  search={search} canComment={canComment} onComment={setCommentFor} />))}</td>))}</tr>))}
        </tbody></table>);
      continue;
    }
    let pageBreak = null;
    if (isPdf && b.page && (i === 0 || blocks[i - 1].page !== b.page)) {
      pageBreak = <div key={`pg-${b.page}`} id={`page-${b.page}`} className="my-4 flex items-center gap-2 text-[0.6875rem] font-medium uppercase text-slate-400"><span className="h-px flex-1 bg-slate-200" />Page {b.page}{b.ocr && <Badge tone="purple">OCR</Badge>}<span className="h-px flex-1 bg-slate-200" /></div>;
    }
    if (pageBreak) rendered.push(pageBreak);
    rendered.push(<Paragraph key={b.id} b={b} focus={focusIds.includes(b.id)} risk={riskByPara[b.id]} comments={commentsByPara[b.id] ?? []} showChanges={showChanges}
      search={search} canComment={canComment} onComment={setCommentFor} />);
  }

  return (
    <div className={cn("flex flex-col bg-slate-100/70", full ? "fixed inset-0 z-40" : "h-full")}>
      <div className="flex flex-wrap items-center gap-1 border-b bg-white px-3 py-1.5">
        <Button variant="ghost" size="iconSm" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.6, z - 0.1))}><ZoomOut /></Button>
        <span className="w-12 text-center text-xs tabular-nums text-slate-500">{Math.round(zoom * 100)}%</span>
        <Button variant="ghost" size="iconSm" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(2, z + 0.1))}><ZoomIn /></Button>
        <span className="mx-1 h-5 w-px bg-slate-200" />
        {!isPdf && <Button variant="ghost" size="sm" onClick={() => setShowChanges((s) => !s)}>{showChanges ? <EyeOff /> : <Eye />}{showChanges ? "Hide tracked changes" : "Show tracked changes"}</Button>}
        {isPdf && <Button variant="ghost" size="sm" onClick={() => setPdfMode((m) => (m === "render" ? "text" : "render"))}><FileText />{pdfMode === "render" ? "Extracted text & anchors" : "Original rendering"}</Button>}
        <div className="ml-auto flex items-center gap-2">
          {!isPdf && <span className="hidden items-center gap-2 text-[0.6875rem] text-slate-500 md:flex"><span className="ins px-1">inserted</span><span className="del px-1">deleted</span><span className="comment-anchor px-1">commented</span></span>}
          <Button variant="ghost" size="iconSm" aria-label="Full screen" onClick={() => setFull((f) => !f)}>{full ? <Minimize2 /> : <Maximize2 />}</Button>
        </div>
      </div>
      {(data.content.warnings?.length ?? 0) > 0 && <div className="border-b bg-amber-50 px-4 py-1.5 text-xs text-amber-900">{data.content.warnings!.join(" · ")}</div>}
      <div className="min-h-0 flex-1 overflow-auto p-4 sm:p-6">
        {isPdf && pdfMode === "render" && data.download_available ? <PdfCanvas versionId={versionId} zoom={zoom} /> : (
          <article className="mx-auto max-w-3xl rounded-md border bg-white px-6 py-8 pr-12 text-[0.9375rem] text-slate-700 shadow-sm sm:px-12" style={{ fontSize: `${15 * zoom}px` }}>
            {rendered}
          </article>
        )}
      </div>
      <Dialog open={!!commentFor} onOpenChange={(o) => !o && setCommentFor(null)} title="Add review comment" description={data.paragraph_clause[commentFor?.id ?? ""] ? `Clause ${data.paragraph_clause[commentFor!.id]}` : undefined}
        footer={<><Button variant="secondary" onClick={() => setCommentFor(null)}>Cancel</Button><Button disabled={!text.trim()} loading={add.isPending}
          onClick={() => commentFor && add.mutate({ text, paragraph_ids: [commentFor.id], referenced_text: commentFor.text.slice(0, 500), is_objection: objection })}>{objection ? "Raise objection" : "Add comment"}</Button></>}>
        <blockquote className="mb-3 border-l-2 border-slate-300 pl-3 text-sm text-slate-600">{commentFor?.text.slice(0, 300)}</blockquote>
        <Textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="Describe the requested change, e.g. 'Change payment from 60 days to 30 days.'" autoFocus />
        <Checkbox className="mt-3" label="This is an objection" checked={objection} onChange={(e) => setObjection(e.target.checked)} />
        {objection ? <p className="mt-1 text-xs text-slate-500">The contract cannot be approved until Legal accepts or overrules it.</p> :
        <p className="mt-2 text-xs text-slate-500">Requested changes are tracked by the comment resolution engine across future versions.</p>}
      </Dialog>
    </div>
  );
}
