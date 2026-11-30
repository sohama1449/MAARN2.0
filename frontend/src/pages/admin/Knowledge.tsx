import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { api, errorMessage } from "../../lib/api";
import { date } from "../../lib/format";
import { LANG_OPTIONS } from "../../lib/i18n";
import { Alert, Button, Card, EmptyState, Field, Input, PageHeader, QueryState, Select, StatusBadge, Table, Td } from "../../components/ui";

export default function AdminKnowledge() {
  const qc = useQueryClient();
  const docs = useQuery({ queryKey: ["knowledge-docs"], queryFn: async () => (await api.get("/knowledge/documents")).data as any[] });
  const [f, setF] = useState({ title: "", publisher: "", source_url: "", published_year: "", language: "en", crops: "", topics: "" });
  const [file, setFile] = useState<File | null>(null);
  const [msg, setMsg] = useState<{ tone: "success" | "error" | "warning"; text: string } | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["knowledge-docs"] });
  const upload = useMutation({
    mutationFn: async () => {
      const fd = new FormData();
      Object.entries(f).forEach(([k, v]) => v && fd.append(k, v));
      fd.append("file", file as File);
      return (await api.post("/knowledge/documents", fd)).data;
    },
    onSuccess: (d) => {
      setMsg(d.status === "ready" ? { tone: "success", text: `Indexed ${d.chunk_count} passages.` } : { tone: "warning", text: `Document stored but not indexed: ${d.error}` });
      setFile(null);
      refresh();
    },
    onError: (e) => setMsg({ tone: "error", text: errorMessage(e) }),
  });
  const toggle = useMutation({ mutationFn: async (id: number) => api.post(`/knowledge/documents/${id}/toggle`), onSuccess: refresh });
  const del = useMutation({ mutationFn: async (id: number) => api.delete(`/knowledge/documents/${id}`), onSuccess: refresh });
  return (
    <>
      <PageHeader title="Knowledge documents" subtitle="Add official, identifiable agricultural documents. Only these documents are used for RAG answers and citations." />
      <Card title="Add document">
        {msg && <div className="mb-3"><Alert tone={msg.tone}>{msg.text}</Alert></div>}
        <div className="grid gap-4 md:grid-cols-3">
          <Field label="Title" required><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
          <Field label="Publisher" required hint="ICAR institute, SAU, KVK, state agriculture department…"><Input value={f.publisher} onChange={(e) => setF({ ...f, publisher: e.target.value })} /></Field>
          <Field label="Source URL"><Input value={f.source_url} onChange={(e) => setF({ ...f, source_url: e.target.value })} /></Field>
          <Field label="Published year"><Input type="number" value={f.published_year} onChange={(e) => setF({ ...f, published_year: e.target.value })} /></Field>
          <Field label="Language"><Select value={f.language} onChange={(e) => setF({ ...f, language: e.target.value })} options={LANG_OPTIONS} /></Field>
          <Field label="Crops (comma-separated)"><Input value={f.crops} onChange={(e) => setF({ ...f, crops: e.target.value })} /></Field>
          <Field label="Topics (comma-separated)" hint="Use 'scheme' for government scheme documents"><Input value={f.topics} onChange={(e) => setF({ ...f, topics: e.target.value })} /></Field>
          <Field label="File (PDF, .txt or .md)" required><input type="file" accept="application/pdf,.txt,.md,text/plain,text/markdown" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-sm" /></Field>
        </div>
        <Button className="mt-4" disabled={!file || f.title.length < 3 || f.publisher.length < 2} loading={upload.isPending} onClick={() => { setMsg(null); upload.mutate(); }}><Upload className="h-4 w-4" /> Upload and index</Button>
      </Card>
      <Card title="Documents" className="mt-6">
        <QueryState isLoading={docs.isLoading} error={docs.error} onRetry={() => docs.refetch()}>
          {!docs.data?.length ? <EmptyState title="No documents yet." /> : (
            <Table head={["Title", "Publisher", "Year", "Passages", "Added", "Status", ""]}>
              {docs.data.map((d) => (
                <tr key={d.id}>
                  <Td>{d.source_url ? <a href={d.source_url} target="_blank" rel="noreferrer" className="text-forest-700 hover:underline">{d.title}</a> : d.title}</Td>
                  <Td>{d.publisher}</Td><Td>{d.published_year ?? "—"}</Td><Td>{d.chunk_count}</Td><Td>{date(d.created_at)}</Td>
                  <Td><StatusBadge status={d.status} />{d.error && <span className="block text-xs text-red-700">{d.error}</span>}</Td>
                  <Td className="space-x-1">
                    {["ready", "disabled"].includes(d.status) && <Button size="sm" variant="secondary" onClick={() => toggle.mutate(d.id)}>{d.status === "ready" ? "Disable" : "Enable"}</Button>}
                    <Button size="sm" variant="danger" onClick={() => window.confirm("Remove this document from the knowledge base?") && del.mutate(d.id)}>Remove</Button>
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </QueryState>
      </Card>
    </>
  );
}
