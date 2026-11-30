import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, BookmarkCheck, MapPin, Search, Store } from "lucide-react";
import { useAuth } from "../../auth/AuthContext";
import { api, errorMessage, fileUrl } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import type { Listing } from "../../lib/types";
import { date, money, qty } from "../../lib/format";
import { Alert, Badge, Button, Card, EmptyState, Field, Input, PageHeader, QueryState, StatusBadge, Textarea } from "../../components/ui";

function useSave() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, saved }: { id: number; saved: boolean }) => (saved ? api.delete(`/marketplace/listings/${id}/save`) : api.post(`/marketplace/listings/${id}/save`)),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["listings"] });
      qc.invalidateQueries({ queryKey: ["listing"] });
    },
  });
}

export default function Marketplace({ savedOnly }: { savedOnly?: boolean }) {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const [f, setF] = useState({ commodity: params.get("commodity") ?? "", state: "", district: "", quality: "", min_quantity_kg: "", max_price_per_quintal: "", q: "" });
  const [applied, setApplied] = useState(f);
  const [page, setPage] = useState(1);
  const save = useSave();
  const res = useQuery({
    queryKey: ["listings", applied, page, savedOnly],
    queryFn: async () => {
      const p: Record<string, any> = { page, page_size: 18, saved: savedOnly || undefined };
      for (const [k, v] of Object.entries(applied)) if (v) p[k] = v;
      return (await api.get("/marketplace/listings", { params: p })).data;
    },
  });

  return (
    <>
      <PageHeader title={savedOnly ? "Saved listings" : "Discover produce"} subtitle="Produce listed by farmers from their recorded harvests." />
      {!savedOnly && (
        <Card className="mb-6">
          <form className="grid gap-3 md:grid-cols-4" onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied(f); }}>
            <Field label="Search"><Input value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} placeholder="title, variety…" /></Field>
            <Field label="Commodity"><Input value={f.commodity} onChange={(e) => setF({ ...f, commodity: e.target.value })} /></Field>
            <Field label="State"><Input value={f.state} onChange={(e) => setF({ ...f, state: e.target.value })} /></Field>
            <Field label="District"><Input value={f.district} onChange={(e) => setF({ ...f, district: e.target.value })} /></Field>
            <Field label="Quality / grade"><Input value={f.quality} onChange={(e) => setF({ ...f, quality: e.target.value })} /></Field>
            <Field label="Minimum available (kg)"><Input type="number" value={f.min_quantity_kg} onChange={(e) => setF({ ...f, min_quantity_kg: e.target.value })} /></Field>
            <Field label="Max price (Rs/quintal)"><Input type="number" value={f.max_price_per_quintal} onChange={(e) => setF({ ...f, max_price_per_quintal: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" className="w-full"><Search className="h-4 w-4" /> Apply filters</Button></div>
          </form>
        </Card>
      )}
      <QueryState isLoading={res.isLoading} error={res.error} onRetry={() => res.refetch()}>
        {!res.data?.items?.length ? (
          <EmptyState icon={<Store className="h-10 w-10" />} title={savedOnly ? "You have not saved any listings." : t("noListings")} />
        ) : (
          <>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {res.data.items.map((l: Listing) => (
                <Card key={l.id} className="flex flex-col">
                  {l.image_file_ids?.[0] ? <img src={fileUrl(l.image_file_ids[0])} alt={l.title} className="mb-3 h-40 w-full rounded-xl object-cover" /> : <div className="mb-3 flex h-40 items-center justify-center rounded-xl bg-cream-100 text-earth-400"><Store className="h-8 w-8" /></div>}
                  <div className="flex items-start justify-between gap-2">
                    <Link to={`/buyer/listings/${l.id}`} className="font-semibold text-forest-900 hover:underline">{l.title}</Link>
                    <button aria-label={l.is_saved ? "Remove from saved" : "Save listing"} onClick={() => save.mutate({ id: l.id, saved: !!l.is_saved })} className="text-forest-700">
                      {l.is_saved ? <BookmarkCheck className="h-5 w-5" /> : <Bookmark className="h-5 w-5" />}
                    </button>
                  </div>
                  <p className="text-sm text-earth-600">{l.commodity}{l.variety ? ` · ${l.variety}` : ""}{l.quality_grade ? ` · Grade ${l.quality_grade}` : ""}</p>
                  <p className="mt-1 flex items-center gap-1 text-xs text-earth-600"><MapPin className="h-3 w-3" />{l.village ? `${l.village}, ` : ""}{l.district}, {l.state}</p>
                  <div className="mt-3 flex items-end justify-between">
                    <div><p className="text-lg font-semibold text-forest-900">{money(l.expected_price)}<span className="text-sm font-normal">/{l.price_unit}</span></p><p className="text-xs text-earth-600">{qty(l.quantity_remaining, l.unit)} available</p></div>
                    {l.is_advance_sale && <Badge tone="amber">Advance sale</Badge>}
                  </div>
                </Card>
              ))}
            </div>
            <div className="mt-6 flex items-center justify-center gap-3 text-sm">
              <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
              <span>Page {page} of {Math.max(1, Math.ceil(res.data.total / res.data.page_size))}</span>
              <Button size="sm" variant="secondary" disabled={page * res.data.page_size >= res.data.total} onClick={() => setPage((p) => p + 1)}>Next</Button>
            </div>
          </>
        )}
      </QueryState>
    </>
  );
}

export function ListingDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const nav = useNavigate();
  const qc = useQueryClient();
  const save = useSave();
  const q = useQuery({ queryKey: ["listing", id], queryFn: async () => (await api.get<Listing>(`/marketplace/listings/${id}`)).data });
  const profile = useQuery({ queryKey: ["buyer-profile"], queryFn: async () => (await api.get("/buyer/profile")).data, enabled: user?.role === "buyer" });
  const [enq, setEnq] = useState({ quantity_requested: "", message: "" });
  const create = useMutation({
    mutationFn: async () => (await api.post("/marketplace/enquiries", { listing_id: Number(id), quantity_requested: Number(enq.quantity_requested), message: enq.message })).data,
    onSuccess: (e) => {
      qc.invalidateQueries({ queryKey: ["enquiries"] });
      nav(`/buyer/enquiries/${e.id}`);
    },
  });
  const l = q.data;
  const verified = profile.data?.profile?.verification_status === "approved";
  return (
    <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
      {l && (
        <>
          <PageHeader title={l.title} subtitle={<>{l.commodity} · listed by {l.farmer_name} · <StatusBadge status={l.status} /></>}
            actions={<Button variant="secondary" onClick={() => save.mutate({ id: l.id, saved: !!l.is_saved })}>{l.is_saved ? "Saved" : "Save listing"}</Button>} />
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              {!!l.image_file_ids.length && <div className="mb-4 grid grid-cols-3 gap-2">{l.image_file_ids.map((fid) => <img key={fid} src={fileUrl(fid)} alt="" className="h-40 w-full rounded-xl object-cover" />)}</div>}
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                <div><dt className="text-earth-600">Price</dt><dd className="text-lg font-semibold">{money(l.expected_price)}/{l.price_unit}</dd></div>
                <div><dt className="text-earth-600">Available</dt><dd>{qty(l.quantity_remaining, l.unit)} of {qty(l.quantity_total, l.unit)}</dd></div>
                <div><dt className="text-earth-600">Minimum order</dt><dd>{qty(l.min_order_quantity, l.unit)}</dd></div>
                <div><dt className="text-earth-600">Quality / grade</dt><dd>{l.quality_grade ?? "Not specified"}</dd></div>
                <div><dt className="text-earth-600">Harvest date</dt><dd>{date(l.harvest_date)}{l.is_advance_sale && <Badge tone="amber">Advance sale</Badge>}</dd></div>
                <div><dt className="text-earth-600">Location</dt><dd>{l.village ? `${l.village}, ` : ""}{l.district}, {l.state}</dd></div>
              </dl>
              {l.description && <p className="mt-4 whitespace-pre-wrap text-sm">{l.description}</p>}
              <p className="mt-4 text-xs text-earth-500">Farmer contact details are shared after an order is confirmed.</p>
            </Card>
            <Card title="Send an enquiry">
              {!verified ? (
                <Alert tone="warning" title="Verification required">Enquiries, offers and orders need an approved business verification. <Link to="/buyer/verification" className="underline">Verify your business</Link></Alert>
              ) : l.status !== "active" ? (
                <Alert tone="info">This listing is not currently accepting enquiries.</Alert>
              ) : (
                <div className="space-y-3">
                  {create.error && <Alert tone="error">{errorMessage(create.error)}</Alert>}
                  <Field label={`Quantity needed (${l.unit})`}><Input type="number" value={enq.quantity_requested} onChange={(e) => setEnq({ ...enq, quantity_requested: e.target.value })} /></Field>
                  <Field label="Message to farmer"><Textarea value={enq.message} onChange={(e) => setEnq({ ...enq, message: e.target.value })} placeholder="Delivery location, timing, quality expectations…" /></Field>
                  <Button className="w-full" disabled={!enq.quantity_requested || !enq.message.trim()} loading={create.isPending} onClick={() => create.mutate()}>Send enquiry</Button>
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </QueryState>
  );
}
