import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../../auth/AuthContext";
import { api, errorMessage } from "../../lib/api";
import type { Order } from "../../lib/types";
import { date, dateTime, label, money, qty } from "../../lib/format";
import { Alert, Badge, Button, Card, EmptyState, Field, PageHeader, QueryState, Select, StatusBadge, Table, Td, Textarea } from "../../components/ui";

const STEPS = ["pending_confirmation", "confirmed", "preparing", "dispatched", "delivered", "completed"];

export function orderPath(role: string | undefined, id: number) {
  return role === "farmer" ? `/farmer/mandi/orders/${id}` : role === "buyer" ? `/buyer/orders/${id}` : `/admin/orders/${id}`;
}

export function OrdersList({ embedded }: { embedded?: boolean }) {
  const { user } = useAuth();
  const [status, setStatus] = useState("");
  const q = useQuery({ queryKey: ["orders", status], queryFn: async () => (await api.get<Order[]>("/marketplace/orders", { params: status ? { status } : {} })).data });
  const body = (
    <Card>
      <div className="mb-3 max-w-xs">
        <Select value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All statuses" options={[...STEPS, "cancelled", "disputed"].map((s) => ({ value: s, label: label(s) }))} />
      </div>
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {!q.data?.length ? <EmptyState title="No orders yet." /> : (
          <Table head={["Order", "Commodity", "Quantity", "Total", "Status", "Payment", "Created", ""]}>
            {q.data.map((o) => (
              <tr key={o.id}>
                <Td>#{o.id}</Td>
                <Td>{o.commodity}</Td>
                <Td>{qty(o.quantity, o.unit)}</Td>
                <Td>{money(o.total_amount)}</Td>
                <Td><StatusBadge status={o.status} /></Td>
                <Td>{label(o.payment_status)}</Td>
                <Td>{date(o.created_at)}</Td>
                <Td><Link className="text-forest-700 hover:underline" to={orderPath(user?.role, o.id)}>Open</Link></Td>
              </tr>
            ))}
          </Table>
        )}
      </QueryState>
    </Card>
  );
  if (embedded) return body;
  return (<><PageHeader title={user?.role === "buyer" ? "Orders & purchase history" : "Orders"} />{body}</>);
}

const ACTION_LABEL: Record<string, string> = {
  confirmed: "Confirm order", preparing: "Mark preparing", dispatched: "Mark dispatched", delivered: "Confirm delivery",
  completed: "Mark completed", cancelled: "Cancel order", disputed: "Raise dispute",
};

export function OrderDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const qc = useQueryClient();
  const [note, setNote] = useState("");
  const [tracking, setTracking] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["order", id], queryFn: async () => (await api.get<Order>(`/marketplace/orders/${id}`)).data });
  const patch = useMutation({
    mutationFn: async (body: any) => api.patch(`/marketplace/orders/${id}`, body),
    onSuccess: () => {
      setNote("");
      qc.invalidateQueries({ queryKey: ["order", id] });
      qc.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (e) => setErr(errorMessage(e)),
  });
  const o = q.data;
  const role = user?.role;
  const stepIdx = o ? STEPS.indexOf(o.status) : -1;
  const cp = o?.counterparty;

  return (
    <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
      {o && (
        <>
          <PageHeader title={`Order #${o.id}`} subtitle={<>{o.commodity} · {qty(o.quantity, o.unit)} · {money(o.total_amount)} · <StatusBadge status={o.status} /></>} />
          {err && <div className="mb-4"><Alert tone="error">{err}</Alert></div>}
          <Card className="mb-6">
            <ol className="flex flex-wrap gap-2">
              {STEPS.map((s, i) => (
                <li key={s} className={`rounded-full px-3 py-1 text-xs font-medium ${stepIdx >= i ? "bg-forest-700 text-white" : "bg-cream-100 text-earth-600"}`}>{i + 1}. {label(s)}</li>
              ))}
              {["cancelled", "disputed"].includes(o.status) && <li><StatusBadge status={o.status} /></li>}
            </ol>
          </Card>
          <div className="grid gap-6 lg:grid-cols-3">
            <Card title="Details" className="lg:col-span-2">
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                <div><dt className="text-earth-600">Price</dt><dd>{money(o.price_per_unit)}/{o.price_unit}</dd></div>
                <div><dt className="text-earth-600">Total</dt><dd>{money(o.total_amount)}</dd></div>
                <div><dt className="text-earth-600">Delivery address</dt><dd>{o.delivery_address}</dd></div>
                <div><dt className="text-earth-600">Expected delivery</dt><dd>{date(o.expected_delivery_date)}</dd></div>
                <div><dt className="text-earth-600">Payment</dt><dd>{label(o.payment_status)} <Badge tone="amber">Not processed by AgriMind</Badge></dd></div>
                <div><dt className="text-earth-600">Tracking note</dt><dd>{o.tracking_note ?? "—"}</dd></div>
                {o.cancel_reason && <div><dt className="text-earth-600">Cancellation reason</dt><dd>{o.cancel_reason}</dd></div>}
                {o.dispute_reason && <div><dt className="text-earth-600">Dispute reason</dt><dd>{o.dispute_reason}</dd></div>}
              </dl>
              <h3 className="mt-6 text-sm font-semibold">History</h3>
              <ul className="mt-2 space-y-1 text-sm">
                {o.events.map((ev) => (
                  <li key={ev.id}>{dateTime(ev.created_at)} — {ev.from_status ? `${label(ev.from_status)} → ` : ""}<strong>{label(ev.to_status)}</strong>{ev.note ? ` (${ev.note})` : ""}</li>
                ))}
              </ul>
            </Card>
            <div className="space-y-6">
              <Card title="Counterparty">
                {cp && (cp.farmer || cp.buyer) ? (
                  <div className="space-y-2 text-sm">{[cp.farmer, cp.buyer].filter(Boolean).map((p: any) => <div key={p.role}><p className="font-medium">{label(p.role)}: {p.name}</p>{p.mobile && <p>{p.mobile} · {p.email}</p>}</div>)}</div>
                ) : cp ? (
                  <div className="text-sm">
                    <p className="font-medium">{cp.name}{cp.contact_person ? ` (${cp.contact_person})` : ""}</p>
                    {cp.mobile ? <p>{cp.mobile} · {cp.email}</p> : <p className="text-earth-600">Contact details are shared after the farmer confirms the order.</p>}
                  </div>
                ) : null}
              </Card>
              {(o.allowed_actions.length > 0 || role !== "admin") && (
                <Card title="Actions">
                  <div className="space-y-3">
                    {o.allowed_actions.length > 0 && (
                      <>
                        <Field label="Note / reason" hint="Required to cancel or dispute"><Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
                        <div className="flex flex-wrap gap-2">
                          {o.allowed_actions.map((a) => (
                            <Button key={a} size="sm" variant={a === "cancelled" || a === "disputed" ? "danger" : "primary"} loading={patch.isPending}
                              onClick={() => { setErr(null); patch.mutate({ status: a, note: note || undefined }); }}>{ACTION_LABEL[a] ?? label(a)}</Button>
                          ))}
                        </div>
                      </>
                    )}
                    {role === "buyer" && o.payment_status === "not_tracked" && !["cancelled"].includes(o.status) && (
                      <Button size="sm" variant="secondary" onClick={() => patch.mutate({ payment_status: "reported_by_buyer" })}>I have paid (report to farmer)</Button>
                    )}
                    {role === "farmer" && o.payment_status === "reported_by_buyer" && (
                      <Button size="sm" variant="secondary" onClick={() => patch.mutate({ payment_status: "confirmed_by_farmer" })}>Confirm payment received</Button>
                    )}
                    {role === "farmer" && !["completed", "cancelled"].includes(o.status) && (
                      <div className="flex gap-2">
                        <input className="flex-1 rounded-lg border border-cream-200 px-2 text-sm" placeholder="Tracking note (vehicle, transporter…)" value={tracking} onChange={(e) => setTracking(e.target.value)} />
                        <Button size="sm" variant="secondary" disabled={!tracking.trim()} onClick={() => patch.mutate({ tracking_note: tracking })}>Save</Button>
                      </div>
                    )}
                  </div>
                </Card>
              )}
            </div>
          </div>
        </>
      )}
    </QueryState>
  );
}
