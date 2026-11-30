import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, errorMessage } from "../../lib/api";
import { date, label, money, qty } from "../../lib/format";
import { Alert, Button, Card, EmptyState, PageHeader, QueryState, Select, StatusBadge, Table, Td } from "../../components/ui";

export default function AdminListings() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("active");
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["admin-listings", status], queryFn: async () => (await api.get("/admin/listings", { params: { status: status || undefined } })).data as any[] });
  const remove = useMutation({
    mutationFn: async (id: number) => {
      const reason = window.prompt("Reason for removing this listing (shown to the farmer)");
      if (!reason) throw new Error("A reason is required.");
      return api.post(`/admin/listings/${id}/remove`, { reason });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-listings"] }),
    onError: (e: any) => setErr(e?.response ? errorMessage(e) : e.message),
  });
  return (
    <>
      <PageHeader title="Marketplace moderation" />
      <Card>
        <div className="mb-4 w-48"><Select value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All" options={["active", "paused", "draft", "sold_out", "deactivated", "removed_by_moderator"].map((s) => ({ value: s, label: label(s) }))} /></div>
        {err && <div className="mb-3"><Alert tone="error">{err}</Alert></div>}
        <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
          {!q.data?.length ? <EmptyState title="No listings with this status." /> : (
            <Table head={["Listing", "Commodity", "District", "Quantity", "Price", "Created", "Status", ""]}>
              {q.data.map((l) => (
                <tr key={l.id}>
                  <Td>{l.title}</Td><Td>{l.commodity}</Td><Td>{l.district}</Td><Td>{qty(l.quantity_total, l.unit)}</Td>
                  <Td>{money(l.expected_price)}/{l.price_unit}</Td><Td>{date(l.created_at)}</Td><Td><StatusBadge status={l.status} /></Td>
                  <Td>{l.status !== "removed_by_moderator" ? <Button size="sm" variant="danger" onClick={() => { setErr(null); remove.mutate(l.id); }}>Remove</Button> : <span className="text-xs text-earth-600">{l.moderation_reason}</span>}</Td>
                </tr>
              ))}
            </Table>
          )}
        </QueryState>
      </Card>
    </>
  );
}
