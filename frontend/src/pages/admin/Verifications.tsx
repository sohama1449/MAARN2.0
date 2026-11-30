import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, errorMessage, fileUrl } from "../../lib/api";
import { dateTime, label } from "../../lib/format";
import { Alert, Badge, Button, Card, EmptyState, Field, PageHeader, QueryState, StatusBadge, Textarea } from "../../components/ui";

export default function AdminVerifications() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-pending"], queryFn: async () => (await api.get("/admin/buyers/pending")).data as any[] });
  const [reason, setReason] = useState<Record<number, string>>({});
  const [err, setErr] = useState<string | null>(null);
  const act = useMutation({
    mutationFn: async ({ id, action }: { id: number; action: string }) => api.post(`/admin/buyers/${id}/${action}`, action === "start-review" ? undefined : { reason: reason[id] || undefined }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-pending"] });
      qc.invalidateQueries({ queryKey: ["admin-dashboard"] });
    },
    onError: (e) => setErr(errorMessage(e)),
  });
  return (
    <>
      <PageHeader title="Buyer verification" subtitle="Review submitted business details and documents. Every decision records the reviewer, time and reason." />
      {err && <div className="mb-4"><Alert tone="error">{err}</Alert></div>}
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {!q.data?.length ? <EmptyState title="No verification requests awaiting review." /> : (
          <div className="space-y-4">
            {q.data.map((r) => (
              <Card key={r.id} title={<span>{r.buyer.business_name} <StatusBadge status={r.status} /></span>}>
                <div className="grid gap-4 text-sm md:grid-cols-3">
                  <div>
                    <p><span className="text-earth-600">Type:</span> {label(r.buyer.business_type)}</p>
                    <p><span className="text-earth-600">Location:</span> {r.buyer.business_location}</p>
                    <p><span className="text-earth-600">Email:</span> {r.buyer.email} {r.buyer.email_verified ? <Badge tone="green">verified</Badge> : <Badge tone="amber">unverified</Badge>}</p>
                    <p><span className="text-earth-600">Mobile:</span> {r.buyer.mobile}</p>
                    <p className="text-xs text-earth-500">Submitted {dateTime(r.created_at)}</p>
                  </div>
                  <div>
                    <p><span className="text-earth-600">GSTIN:</span> {r.submitted_gstin ?? "Not provided"} {r.submitted_gstin && <Badge tone="green">checksum valid</Badge>}</p>
                    <p><span className="text-earth-600">Registration no.:</span> {r.submitted_registration_number ?? "Not provided"}</p>
                    <p><span className="text-earth-600">Address:</span> {r.submitted_address}</p>
                    {r.buyer_notes && <p><span className="text-earth-600">Notes:</span> {r.buyer_notes}</p>}
                    <p className="mt-2 font-medium">Documents</p>
                    {!r.documents.length ? <p className="text-earth-600">None uploaded</p> : r.documents.map((d: any) => <a key={d.id} href={fileUrl(d.id)} target="_blank" rel="noreferrer" className="block text-forest-700 hover:underline">{d.name}</a>)}
                  </div>
                  <div className="space-y-2">
                    <Field label="Reason / note"><Textarea rows={2} value={reason[r.id] ?? ""} onChange={(e) => setReason({ ...reason, [r.id]: e.target.value })} /></Field>
                    <div className="flex flex-wrap gap-2">
                      {r.status === "pending" && <Button size="sm" variant="secondary" onClick={() => act.mutate({ id: r.id, action: "start-review" })}>Start review</Button>}
                      <Button size="sm" onClick={() => act.mutate({ id: r.id, action: "approve" })}>Approve</Button>
                      <Button size="sm" variant="earth" disabled={!reason[r.id]} onClick={() => act.mutate({ id: r.id, action: "request-info" })}>Request info</Button>
                      <Button size="sm" variant="danger" disabled={!reason[r.id]} onClick={() => act.mutate({ id: r.id, action: "reject" })}>Reject</Button>
                    </div>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}
      </QueryState>
    </>
  );
}
