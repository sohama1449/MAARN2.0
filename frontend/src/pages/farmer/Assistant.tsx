import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, MessageSquarePlus, Send, Trash2, User as UserIcon } from "lucide-react";
import { api, errorMessage } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { OPEN_CYCLE_STATUSES, useCycles } from "../../lib/hooks";
import { date, label } from "../../lib/format";
import { Alert, Badge, Button, Card, PageHeader, Select, Textarea, cx } from "../../components/ui";
import { SourceList } from "./AnalysisView";

interface Msg {
  role: "user" | "assistant" | "system";
  content: string;
  meta?: any;
}

export default function Assistant() {
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const cycles = useCycles({ status: OPEN_CYCLE_STATUSES });
  const [convId, setConvId] = useState<number | null>(null); // conversation new messages are added to
  const [selected, setSelected] = useState<number | null>(null); // conversation opened from the list
  const [cycleId, setCycleId] = useState("");
  const [text, setText] = useState("");
  const [local, setLocal] = useState<Msg[]>([]);
  const endRef = useRef<HTMLDivElement>(null);
  const convs = useQuery({ queryKey: ["chat-convs"], queryFn: async () => (await api.get("/chat/history")).data as any[] });
  const msgs = useQuery({
    queryKey: ["chat", selected],
    queryFn: async () => (await api.get("/chat/history", { params: { conversation_id: selected } })).data as Msg[],
    enabled: !!selected,
    staleTime: Infinity,
  });
  const open = (id: number | null) => {
    if (id) qc.invalidateQueries({ queryKey: ["chat", id] });
    setSelected(id);
    setConvId(id);
    setLocal([]);
  };
  useEffect(() => endRef.current?.scrollIntoView({ behavior: "smooth" }), [msgs.data, local]);

  const send = useMutation({
    mutationFn: async (message: string) =>
      (await api.post("/chat/message", { message, conversation_id: convId ?? undefined, crop_cycle_id: cycleId ? Number(cycleId) : undefined, language: lang })).data,
    onMutate: (message) => setLocal((l) => [...l, { role: "user", content: message }]),
    onSuccess: (data) => {
      if (data.ai_status !== "ok") {
        setLocal((l) => [...l, { role: "system", content: data.message || "The AI service is unavailable.", meta: data }]);
      } else {
        setLocal((l) => [...l, { role: "assistant", content: data.answer, meta: data }]);
      }
      if (!convId) setConvId(data.conversation_id);
      qc.invalidateQueries({ queryKey: ["chat-convs"] });
    },
    onError: (e) => setLocal((l) => [...l, { role: "system", content: errorMessage(e) }]),
  });

  const del = useMutation({
    mutationFn: async (id: number) => api.delete(`/chat/${id}`),
    onSuccess: () => {
      open(null);
      qc.invalidateQueries({ queryKey: ["chat-convs"] });
    },
  });

  // Messages loaded for an opened conversation, followed by messages exchanged in this view.
  const shown: Msg[] = [...(selected ? msgs.data || [] : []), ...local];

  return (
    <>
      <PageHeader title={t("assistant")} subtitle="Ask in English, मराठी or हिंदी. Answers are grounded in your records, live data and cited documents." />
      <div className="grid gap-6 lg:grid-cols-4">
        <Card title="Conversations" actions={<Button size="sm" variant="secondary" onClick={() => open(null)}><MessageSquarePlus className="h-4 w-4" /> New</Button>}>
          {!convs.data?.length ? <p className="text-sm text-earth-600">No conversations yet.</p> : (
            <ul className="space-y-1">
              {convs.data.map((c) => (
                <li key={c.id} className={cx("group flex items-center justify-between rounded-lg px-2 py-1.5 text-sm", convId === c.id ? "bg-forest-50" : "hover:bg-cream-50")}>
                  <button className="flex-1 truncate text-left" onClick={() => open(c.id)}>{c.title}<span className="block text-xs text-earth-500">{date(c.updated_at)}</span></button>
                  <button aria-label="Delete conversation" className="hidden text-red-700 group-hover:block" onClick={() => window.confirm("Delete conversation?") && del.mutate(c.id)}><Trash2 className="h-4 w-4" /></button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card className="flex flex-col lg:col-span-3">
          <div className="mb-3 max-w-sm">
            <Select value={cycleId} onChange={(e) => setCycleId(e.target.value)} placeholder="Context: latest crop on my first farm" options={(cycles.data || []).map((c) => ({ value: c.id, label: `Context: ${c.crop_name} (${c.farm_name})` }))} />
          </div>
          <div className="min-h-[360px] flex-1 space-y-4 overflow-y-auto rounded-xl bg-cream-50 p-4" aria-live="polite">
            {!shown.length && <p className="text-center text-sm text-earth-600">{t("askPlaceholder")}</p>}
            {shown.map((m, i) => (
              <div key={i} className={cx("flex gap-3", m.role === "user" && "justify-end")}>
                {m.role !== "user" && <span className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-forest-700 text-white"><Bot className="h-4 w-4" /></span>}
                <div className={cx("max-w-[80%] rounded-2xl px-4 py-2 text-sm", m.role === "user" ? "bg-forest-700 text-white" : m.role === "system" ? "bg-amber-50 text-amber-900" : "bg-white text-forest-900 shadow-sm")}>
                  <p className="whitespace-pre-wrap">{m.content}</p>
                  {m.meta && m.role !== "user" && (
                    <div className="mt-2 space-y-1 border-t border-cream-100 pt-2 text-xs text-earth-600">
                      {(m.meta.routed_agents || m.meta.agents) && <p>Agents: {(m.meta.routed_agents || m.meta.agents || []).map((a: string) => <Badge key={a}>{label(a)}</Badge>)}</p>}
                      {!!m.meta.missing_information?.length && <p>Missing: {m.meta.missing_information.slice(0, 4).join("; ")}</p>}
                      {!!m.meta.sources?.length && <details><summary className="cursor-pointer">Sources</summary><SourceList sources={m.meta.sources} /></details>}
                    </div>
                  )}
                </div>
                {m.role === "user" && <span className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-earth-500 text-white"><UserIcon className="h-4 w-4" /></span>}
              </div>
            ))}
            {send.isPending && <p className="text-sm text-earth-600">Agents are working…</p>}
            <div ref={endRef} />
          </div>
          <form
            className="mt-3 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const m = text.trim();
              if (!m) return;
              setText("");
              send.mutate(m);
            }}
          >
            <Textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} placeholder={t("askPlaceholder")} className="flex-1"
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); (e.currentTarget.form as HTMLFormElement).requestSubmit(); } }} />
            <Button type="submit" loading={send.isPending} aria-label={t("ask")}><Send className="h-4 w-4" /></Button>
          </form>
          {send.error && <Alert tone="error">{errorMessage(send.error)}</Alert>}
        </Card>
      </div>
    </>
  );
}
