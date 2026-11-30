import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { BookOpen, ExternalLink } from "lucide-react";
import { api, errorMessage } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Alert, Badge, Button, Card, EmptyState, Field, Input, PageHeader, QueryState, Textarea } from "../../components/ui";

export default function Knowledge() {
  const { t, lang } = useI18n();
  const docs = useQuery({ queryKey: ["knowledge-docs"], queryFn: async () => (await api.get("/knowledge/documents")).data as any[] });
  const [question, setQuestion] = useState("");
  const [crop, setCrop] = useState("");
  const ask = useMutation({ mutationFn: async () => (await api.post("/knowledge/ask", { question, crop: crop || undefined, language: lang })).data });
  const a = ask.data;
  const ready = (docs.data || []).filter((d) => d.status === "ready");
  return (
    <>
      <PageHeader title={t("knowledge")} subtitle="Answers come only from identified agricultural documents (ICAR, agricultural universities, KVKs, government departments) added by administrators." />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Ask the knowledge base" className="lg:col-span-2">
          <div className="space-y-3">
            <Field label="Question"><Textarea value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="e.g. How should thrips be monitored in onion?" /></Field>
            <Field label="Crop (optional)"><Input value={crop} onChange={(e) => setCrop(e.target.value)} /></Field>
            <Button disabled={question.trim().length < 3} loading={ask.isPending} onClick={() => ask.mutate()}>{t("ask")}</Button>
            {ask.error && <Alert tone="error">{errorMessage(ask.error)}</Alert>}
            {a?.status === "no_sources" && <Alert tone="warning">{a.message}</Alert>}
            {a?.status === "not_configured" && <Alert tone="warning" title="AI service not configured">{a.message} Relevant passages are shown below.</Alert>}
            {a?.status === "unavailable" && <Alert tone="warning">{a.message}</Alert>}
            {a?.answer && <div className="whitespace-pre-wrap rounded-xl bg-cream-50 p-4 text-sm">{a.answer}</div>}
            {!!a?.citations?.length && (
              <div>
                <p className="text-sm font-medium">Citations</p>
                <ul className="mt-1 space-y-1 text-sm">
                  {a.citations.map((c: any) => (
                    <li key={c.label}><Badge>{c.label}</Badge> {c.title} — {c.publisher}{c.page ? `, p.${c.page}` : ""} {c.url && <a href={c.url} target="_blank" rel="noreferrer" className="inline-flex items-center text-forest-700"><ExternalLink className="h-3 w-3" /></a>}</li>
                  ))}
                </ul>
              </div>
            )}
            {!!a?.passages?.length && (
              <ul className="space-y-2">
                {a.passages.map((p: any, i: number) => (
                  <li key={i} className="rounded-xl border border-cream-200 p-3 text-sm"><p className="text-xs font-medium text-earth-700">{p.title} — {p.publisher}{p.page ? `, p.${p.page}` : ""}</p><p className="mt-1 whitespace-pre-wrap">{p.text}</p></li>
                ))}
              </ul>
            )}
          </div>
        </Card>
        <Card title="Installed documents">
          <QueryState isLoading={docs.isLoading} error={docs.error}>
            {!ready.length ? <EmptyState icon={<BookOpen className="h-8 w-8" />} title="No documents installed yet">Your administrator can add official agricultural documents.</EmptyState> : (
              <ul className="space-y-2 text-sm">
                {ready.map((d) => (
                  <li key={d.id}><p className="font-medium">{d.title}</p><p className="text-xs text-earth-600">{d.publisher}{d.published_year ? ` · ${d.published_year}` : ""} · {d.chunk_count} passages</p></li>
                ))}
              </ul>
            )}
          </QueryState>
        </Card>
      </div>
    </>
  );
}
