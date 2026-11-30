import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { api, errorMessage, fileUrl } from "../../lib/api";
import { dateTime } from "../../lib/format";
import { Alert, Button, Card, Field, Input, PageHeader, QueryState, StatusBadge, Textarea } from "../../components/ui";

export default function BuyerVerification() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["buyer-profile"], queryFn: async () => (await api.get("/buyer/profile")).data });
  const p = q.data?.profile;
  const [v, setV] = useState({ gstin: "", business_registration_number: "", business_address: "", notes: "" });
  const [docs, setDocs] = useState<{ id: number; name: string }[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const upload = async (file: File) => {
    setUploading(true);
    setErr(null);
    const fd = new FormData();
    fd.append("purpose", "buyer_verification");
    fd.append("file", file);
    try {
      const { data } = await api.post("/files", fd);
      setDocs((d) => [...d, { id: data.id, name: data.original_name }]);
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setUploading(false);
    }
  };
  const submit = useMutation({
    mutationFn: async () => api.post("/buyer/verification", {
      gstin: v.gstin || undefined, business_registration_number: v.business_registration_number || undefined,
      business_address: v.business_address, notes: v.notes || undefined, document_file_ids: docs.map((d) => d.id),
    }),
    onSuccess: () => {
      setDocs([]);
      qc.invalidateQueries({ queryKey: ["buyer-profile"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (e) => setErr(errorMessage(e)),
  });
  const canSubmit = p && ["not_submitted", "rejected", "more_information_required"].includes(p.verification_status);

  return (
    <>
      <PageHeader title="Business verification" subtitle="Verification is reviewed by AgriMind administrators. GSTIN is optional for some buyer types; provide whatever applies to your business." />
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {p && (
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <Card title={<span>Current status <StatusBadge status={p.verification_status} /></span>}>
                <div className="grid gap-4 sm:grid-cols-2 text-sm">
                  <div><p className="font-medium">You can</p><ul className="list-disc pl-5">{q.data.permissions.allowed.map((a: string) => <li key={a}>{a}</li>)}</ul></div>
                  {!!q.data.permissions.restricted.length && <div><p className="font-medium">Not yet permitted</p><ul className="list-disc pl-5 text-earth-700">{q.data.permissions.restricted.map((a: string) => <li key={a}>{a}</li>)}</ul></div>}
                </div>
              </Card>
              {canSubmit && (
                <Card title="Submit verification">
                  <div className="space-y-4">
                    {err && <Alert tone="error">{err}</Alert>}
                    <div className="grid gap-4 sm:grid-cols-2">
                      <Field label="GSTIN (if applicable)"><Input className="uppercase" value={v.gstin} onChange={(e) => setV({ ...v, gstin: e.target.value })} /></Field>
                      <Field label="Business registration / APMC licence number"><Input value={v.business_registration_number} onChange={(e) => setV({ ...v, business_registration_number: e.target.value })} /></Field>
                    </div>
                    <Field label="Business address" required><Textarea value={v.business_address} onChange={(e) => setV({ ...v, business_address: e.target.value })} /></Field>
                    <Field label="Notes for the reviewer"><Textarea rows={2} value={v.notes} onChange={(e) => setV({ ...v, notes: e.target.value })} /></Field>
                    <Field label="Supporting documents" hint="PDF or image: licence, registration certificate, GST certificate.">
                      <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-cream-200 px-3 py-2 text-sm hover:bg-cream-50">
                        <FileUp className="h-4 w-4" /> {uploading ? "Uploading…" : "Upload document"}
                        <input type="file" className="hidden" accept="application/pdf,image/jpeg,image/png,image/webp" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
                      </label>
                      <ul className="mt-2 text-sm">{docs.map((d) => <li key={d.id}>• {d.name}</li>)}</ul>
                    </Field>
                    <Button loading={submit.isPending} disabled={v.business_address.trim().length < 5} onClick={() => { setErr(null); submit.mutate(); }}>Submit for review</Button>
                  </div>
                </Card>
              )}
            </div>
            <Card title="Request history">
              {!q.data.verification_requests.length ? <p className="text-sm text-earth-600">No requests submitted yet.</p> : (
                <ul className="space-y-3 text-sm">
                  {q.data.verification_requests.map((r: any) => (
                    <li key={r.id} className="rounded-xl border border-cream-200 p-3">
                      <div className="flex justify-between"><span>{dateTime(r.created_at)}</span><StatusBadge status={r.status} /></div>
                      {r.review_reason && <p className="mt-1 text-earth-700">Reviewer: {r.review_reason}</p>}
                      {r.documents.map((d: any) => <a key={d.id} href={fileUrl(d.id)} target="_blank" rel="noreferrer" className="block text-forest-700 hover:underline">{d.name}</a>)}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        )}
      </QueryState>
    </>
  );
}
