import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, MessageSquarePlus, Send, Square, Trash2, User as UserIcon } from "lucide-react";
import { toast } from "sonner";
import { Button, Textarea } from "@/components/ui";
import { AgreementPicker } from "@/components/common/AgreementPicker";
import { Markdown, ModeBadge } from "@/components/common/domain";
import { api, streamPost } from "@/services/api";
import { cn, relTime } from "@/utils/format";

interface Source { type: string; title: string; link: string; excerpt?: string; score?: number; clause_ref?: string | null }
interface Msg { id?: string; role: "user" | "assistant"; content: string; sources?: Source[]; mode?: string | null; verified?: boolean | null; streaming?: boolean }

export default function Assistant() {
  const qc = useQueryClient();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [agreementId, setAgreementId] = useState("");
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const sessions = useQuery({ queryKey: ["chat-sessions"], queryFn: () => api.get<{ id: string; title: string; agreement_id: string | null; updated_at: string }[]>("/assistant/sessions") });
  const sugg = useQuery({ queryKey: ["chat-suggestions"], queryFn: () => api.get<{ suggestions: string[]; mode: string }>("/assistant/suggestions") });
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  const open = async (id: string) => {
    const s = await api.get<{ id: string; agreement_id: string | null; messages: Msg[] }>(`/assistant/sessions/${id}`);
    setSessionId(s.id); setAgreementId(s.agreement_id ?? ""); setMessages(s.messages);
  };
  const remove = async (id: string) => { await api.del(`/assistant/sessions/${id}`); if (id === sessionId) { setSessionId(null); setMessages([]); } qc.invalidateQueries({ queryKey: ["chat-sessions"] }); };
  const send = async (text: string) => {
    if (!text.trim() || busy) return;
    setInput(""); setBusy(true);
    setMessages((m) => [...m, { role: "user", content: text }, { role: "assistant", content: "", streaming: true }]);
    abort.current = new AbortController();
    const patch = (fn: (m: Msg) => Msg) => setMessages((ms) => ms.map((m, i) => (i === ms.length - 1 ? fn(m) : m)));
    try {
      await streamPost("/assistant/chat", { message: text, session_id: sessionId, agreement_id: agreementId || null }, (e) => {
        if (e.type === "session") setSessionId(e.session_id);
        else if (e.type === "meta") patch((m) => ({ ...m, sources: e.sources, mode: e.mode }));
        else if (e.type === "token") patch((m) => ({ ...m, content: m.content + e.text }));
        else if (e.type === "done") patch((m) => ({ ...m, content: e.content, verified: e.verified, streaming: false }));
      }, abort.current.signal);
    } catch (e) {
      if ((e as Error).name !== "AbortError") { toast.error((e as Error).message); patch((m) => ({ ...m, content: m.content || "The request failed.", streaming: false })); }
      else patch((m) => ({ ...m, streaming: false, content: m.content + "\n\n_Stopped._" }));
    } finally { setBusy(false); qc.invalidateQueries({ queryKey: ["chat-sessions"] }); }
  };

  return (
    <div className="flex h-full">
      <aside className="hidden w-72 shrink-0 flex-col border-r bg-white md:flex">
        <div className="border-b p-3"><Button className="w-full" variant="secondary" onClick={() => { setSessionId(null); setMessages([]); }}><MessageSquarePlus /> New conversation</Button></div>
        <ul className="flex-1 overflow-y-auto p-2">{sessions.data?.map((s) => (
          <li key={s.id} className={cn("group flex items-center rounded-md", s.id === sessionId && "bg-primary-soft")}>
            <button onClick={() => open(s.id)} className="min-w-0 flex-1 px-3 py-2 text-left"><p className="truncate text-[0.8125rem] font-medium">{s.title}</p><p className="text-[0.6875rem] text-slate-400">{relTime(s.updated_at)}</p></button>
            <button onClick={() => remove(s.id)} className="invisible p-2 text-slate-400 hover:text-red-600 group-hover:visible" aria-label="Delete conversation"><Trash2 className="h-3.5 w-3.5" /></button>
          </li>))}
          {sessions.data?.length === 0 && <p className="p-3 text-xs text-slate-400">No conversations yet.</p>}</ul>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-2 border-b bg-white px-4 py-2.5">
          <Bot className="h-5 w-5 text-primary" /><h1 className="text-sm font-semibold">AI Assistant</h1><ModeBadge mode={sugg.data?.mode} />
          <div className="ml-auto w-full sm:w-80"><AgreementPicker value={agreementId} onChange={setAgreementId} allLabel="All accessible documents & policies" ariaLabel="Document scope" /></div>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-6">
          <div className="mx-auto max-w-3xl space-y-5">
            {messages.length === 0 && (
              <div className="py-8 text-center">
                <Bot className="mx-auto mb-3 h-10 w-10 text-primary" /><p className="text-base font-semibold">Ask about agreements, risks, comments and policies</p>
                <p className="mx-auto mt-1 max-w-lg text-sm text-slate-500">Structured questions are answered from permission-filtered data; document questions use retrieval with citations. Answers are not legal advice.</p>
                <div className="mt-6 grid gap-2 sm:grid-cols-2">{sugg.data?.suggestions.map((s) => (
                  <button key={s} onClick={() => send(s)} className="rounded-lg border bg-white px-3 py-2.5 text-left text-[0.8125rem] text-slate-700 hover:border-primary/40">{s}</button>))}</div>
              </div>)}
            {messages.map((m, i) => (
              <div key={i} className={cn("flex gap-3", m.role === "user" && "flex-row-reverse")}>
                <span className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-full", m.role === "user" ? "bg-slate-200" : "bg-primary-soft text-primary")}>{m.role === "user" ? <UserIcon className="h-4 w-4" /> : <Bot className="h-4 w-4" />}</span>
                <div className={cn("max-w-[85%] rounded-lg px-4 py-3", m.role === "user" ? "bg-primary text-white" : "border bg-white")}>
                  {m.role === "user" ? <p className="whitespace-pre-wrap text-sm">{m.content}</p> : <>
                    {m.content ? <Markdown text={m.content} /> : <span className="inline-flex gap-1"><span className="h-2 w-2 animate-bounce rounded-full bg-slate-300" /><span className="h-2 w-2 animate-bounce rounded-full bg-slate-300 [animation-delay:150ms]" /><span className="h-2 w-2 animate-bounce rounded-full bg-slate-300 [animation-delay:300ms]" /></span>}                  </>}
                </div>
              </div>))}
            <div ref={end} />
          </div>
        </div>
        <div className="border-t bg-white p-3">
          <form className="mx-auto flex max-w-3xl gap-2" onSubmit={(e) => { e.preventDefault(); send(input); }}>
            <Textarea value={input} onChange={(e) => setInput(e.target.value)} rows={1} className="min-h-[44px] resize-none" placeholder="Ask a question… (Enter to send, Shift+Enter for a new line)"
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }} aria-label="Message" />
            {busy ? <Button type="button" variant="secondary" onClick={() => abort.current?.abort()}><Square /> Stop</Button> : <Button type="submit" disabled={!input.trim()}><Send /> Send</Button>}
          </form>
        </div>
      </div>
    </div>
  );
}
