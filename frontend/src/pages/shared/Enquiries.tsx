import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../../auth/AuthContext";
import { api, errorMessage } from "../../lib/api";
import type { Enquiry } from "../../lib/types";
import { dateTime, money, qty } from "../../lib/format";
import { MASS_UNITS } from "../../lib/hooks";
import { Alert, Badge, Button, Card, EmptyState, Field, Input, PageHeader, QueryState, Select, StatusBadge, Table, Td, Textarea, cx } from "../../components/ui";

export function EnquiriesList({ embedded }: { embedded?: boolean }) {
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["enquiries"], queryFn: async () => (await api.get<Enquiry[]>("/marketplace/enquiries")).data });
  const base = user?.role === "farmer" ? "/farmer/mandi/enquiries" : "/buyer/enquiries";
  const body = (
    <Card>
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {!q.data?.length ? (
          <EmptyState title="No enquiries yet." />
        ) : (
          <Table head={["Listing", user?.role === "farmer" ? "Buyer" : "Farmer", "Quantity", "Status", "Updated", ""]}>
            {q.data.map((e) => (
              <tr key={e.id}>
                <Td>{e.listing_title}<span className="block text-xs text-earth-600">{e.commodity}</span></Td>
                <Td>{e.counterparty_name}</Td>
                <Td>{qty(e.quantity_requested, e.listing_unit)}</Td>
                <Td><StatusBadge status={e.status} /></Td>
                <Td>{dateTime(e.updated_at)}</Td>
                <Td><Link to={`${base}/${e.id}`} className="text-forest-700 hover:underline">Open</Link></Td>
              </tr>
            ))}
          </Table>
        )}
      </QueryState>
    </Card>
  );
  if (embedded) return body;
  return (
    <>
      <PageHeader title="Enquiries" subtitle="Your conversations and negotiations with farmers." />
      {body}
    </>
  );
}

export function EnquiryDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [msg, setMsg] = useState("");
  const [offer, setOffer] = useState({ quantity: "", price_per_unit: "", price_unit: "quintal", delivery_terms: "" });
  const [orderForm, setOrderForm] = useState({ delivery_address: "", expected_delivery_date: "" });
  const [err, setErr] = useState<string | null>(null);
  const key = ["enquiry", id];
  const q = useQuery({ queryKey: key, queryFn: async () => (await api.get<Enquiry>(`/marketplace/enquiries/${id}`)).data });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: key });
    qc.invalidateQueries({ queryKey: ["enquiries"] });
  };
  const onErr = (e: unknown) => setErr(errorMessage(e));
  const send = useMutation({ mutationFn: async () => api.post(`/marketplace/enquiries/${id}/messages`, { body: msg }), onSuccess: () => { setMsg(""); refresh(); }, onError: onErr });
  const makeOffer = useMutation({
    mutationFn: async () => api.post("/marketplace/offers", { enquiry_id: Number(id), quantity: Number(offer.quantity), price_per_unit: Number(offer.price_per_unit), price_unit: offer.price_unit, delivery_terms: offer.delivery_terms || undefined }),
    onSuccess: refresh,
    onError: onErr,
  });
  const respond = useMutation({ mutationFn: async ({ oid, action }: { oid: number; action: string }) => api.post(`/marketplace/offers/${oid}/respond`, { action }), onSuccess: refresh, onError: onErr });
  const act = useMutation({ mutationFn: async (action: string) => api.post(`/marketplace/enquiries/${id}/action`, { action, reason: msg || undefined }), onSuccess: refresh, onError: onErr });
  const order = useMutation({
    mutationFn: async (offerId: number) => (await api.post("/marketplace/orders", { offer_id: offerId, delivery_address: orderForm.delivery_address, expected_delivery_date: orderForm.expected_delivery_date || undefined })).data,
    onSuccess: (o) => {
      qc.invalidateQueries({ queryKey: ["orders"] });
      nav(`/buyer/orders/${o.id}`);
    },
    onError: onErr,
  });

  const e = q.data;
  const role = user?.role;
  const open = e && ["open", "responded", "negotiating"].includes(e.status);
  const accepted = e?.offers.find((o) => o.status === "accepted");

  return (
    <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
      {e && (
        <>
          <PageHeader title={e.listing_title ?? "Enquiry"} subtitle={<>{e.commodity} · with {e.counterparty_name} · <StatusBadge status={e.status} /></>}
            actions={e.order_id ? <Link to={role === "farmer" ? `/farmer/mandi/orders/${e.order_id}` : `/buyer/orders/${e.order_id}`}><Button>View order #{e.order_id}</Button></Link> : undefined} />
          {err && <div className="mb-4"><Alert tone="error">{err}</Alert></div>}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card title="Conversation" className="lg:col-span-2">
              <div className="space-y-3">
                <div className="rounded-xl bg-cream-50 p-3 text-sm">
                  <p className="text-xs text-earth-600">Enquiry · {dateTime(e.created_at)} · requested {qty(e.quantity_requested, e.listing_unit)}</p>
                  <p>{e.message}</p>
                </div>
                {e.messages.map((m) => (
                  <div key={m.id} className={cx("rounded-xl p-3 text-sm", m.sender_id === user?.id ? "ml-10 bg-forest-50" : "mr-10 bg-white border border-cream-200")}>
                    <p className="text-xs text-earth-600">{m.sender_id === user?.id ? "You" : e.counterparty_name} · {dateTime(m.created_at)}</p>
                    <p className="whitespace-pre-wrap">{m.body}</p>
                  </div>
                ))}
                {e.closed_reason && <Alert tone="info">Closed: {e.closed_reason}</Alert>}
                {(open || e.status === "accepted") && (
                  <div className="space-y-2">
                    <Textarea value={msg} onChange={(x) => setMsg(x.target.value)} placeholder="Write a message (also used as the reason when rejecting/withdrawing)" />
                    <div className="flex flex-wrap gap-2">
                      <Button disabled={!msg.trim()} loading={send.isPending} onClick={() => { setErr(null); send.mutate(); }}>Send message</Button>
                      {role === "farmer" && open && <Button variant="danger" onClick={() => window.confirm("Reject this enquiry?") && act.mutate("reject")}>Reject enquiry</Button>}
                      {role === "buyer" && (open || e.status === "accepted") && <Button variant="secondary" onClick={() => window.confirm("Withdraw this enquiry?") && act.mutate("withdraw")}>Withdraw</Button>}
                    </div>
                  </div>
                )}
              </div>
            </Card>
            <div className="space-y-6">
              <Card title="Offers">
                {!e.offers.length ? <p className="text-sm text-earth-600">No offers yet.</p> : (
                  <ul className="space-y-2">
                    {e.offers.map((o) => {
                      const mine = o.proposed_by_id === user?.id;
                      return (
                        <li key={o.id} className="rounded-xl border border-cream-200 p-3 text-sm">
                          <div className="flex items-center justify-between">
                            <span className="font-medium">{qty(o.quantity, e.listing_unit)} @ {money(o.price_per_unit)}/{o.price_unit}</span>
                            <StatusBadge status={o.status} />
                          </div>
                          <p className="text-xs text-earth-600">{mine ? "Your offer" : `From ${o.proposer_role}`} · {dateTime(o.created_at)}</p>
                          {o.delivery_terms && <p className="mt-1 text-xs">{o.delivery_terms}</p>}
                          {o.status === "pending" && (
                            <div className="mt-2 flex gap-2">
                              {mine ? (
                                <Button size="sm" variant="secondary" onClick={() => respond.mutate({ oid: o.id, action: "withdraw" })}>Withdraw</Button>
                              ) : (
                                <>
                                  <Button size="sm" onClick={() => respond.mutate({ oid: o.id, action: "accept" })}>Accept</Button>
                                  <Button size="sm" variant="secondary" onClick={() => respond.mutate({ oid: o.id, action: "reject" })}>Reject</Button>
                                </>
                              )}
                            </div>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </Card>
              {open && (
                <Card title={e.offers.some((o) => o.status === "pending" && o.proposed_by_id !== user?.id) ? "Counter-offer" : "Make an offer"}>
                  <div className="space-y-3">
                    <Field label={`Quantity (${e.listing_unit})`}><Input type="number" value={offer.quantity} onChange={(x) => setOffer({ ...offer, quantity: x.target.value })} /></Field>
                    <div className="grid grid-cols-2 gap-2">
                      <Field label="Price (Rs)"><Input type="number" value={offer.price_per_unit} onChange={(x) => setOffer({ ...offer, price_per_unit: x.target.value })} /></Field>
                      <Field label="Per"><Select value={offer.price_unit} onChange={(x) => setOffer({ ...offer, price_unit: x.target.value })} options={MASS_UNITS} /></Field>
                    </div>
                    <Field label="Delivery terms"><Textarea rows={2} value={offer.delivery_terms} onChange={(x) => setOffer({ ...offer, delivery_terms: x.target.value })} /></Field>
                    <Button className="w-full" disabled={!offer.quantity || !offer.price_per_unit} loading={makeOffer.isPending} onClick={() => { setErr(null); makeOffer.mutate(); }}>Send offer</Button>
                  </div>
                </Card>
              )}
              {role === "buyer" && e.status === "accepted" && accepted && (
                <Card title="Place order">
                  <p className="mb-3 text-sm">Accepted: {qty(accepted.quantity, e.listing_unit)} at {money(accepted.price_per_unit)}/{accepted.price_unit}. Quantity is reserved when the order is placed.</p>
                  <Field label="Delivery address"><Textarea rows={2} value={orderForm.delivery_address} onChange={(x) => setOrderForm({ ...orderForm, delivery_address: x.target.value })} /></Field>
                  <Field label="Expected delivery date"><Input type="date" value={orderForm.expected_delivery_date} onChange={(x) => setOrderForm({ ...orderForm, expected_delivery_date: x.target.value })} /></Field>
                  <Button className="mt-3 w-full" disabled={orderForm.delivery_address.trim().length < 5} loading={order.isPending} onClick={() => { setErr(null); order.mutate(accepted.id); }}>Place order</Button>
                  <p className="mt-2 text-xs text-earth-600"><Badge tone="amber">No payment processing</Badge> AgriMind does not take or confirm payments.</p>
                </Card>
              )}
            </div>
          </div>
        </>
      )}
    </QueryState>
  );
}
