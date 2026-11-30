import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImagePlus, Plus } from "lucide-react";
import { api, errorMessage, fileUrl } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import type { Listing } from "../../lib/types";
import { MASS_UNITS, useCycles } from "../../lib/hooks";
import { date, money, qty } from "../../lib/format";
import { Alert, Button, Card, EmptyState, Field, Input, Modal, PageHeader, QueryState, Select, StatusBadge, Table, Tabs, Td, Textarea } from "../../components/ui";
import { EnquiriesList } from "../shared/Enquiries";
import { OrdersList } from "../shared/Orders";

type Tab = "listings" | "enquiries" | "orders";

export default function FarmerMandi() {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<Tab>("listings");
  const [creating, setCreating] = useState<string | null>(null);
  useEffect(() => {
    const c = params.get("cycle");
    if (c) {
      setCreating(c);
      setParams({}, { replace: true });
    }
  }, [params, setParams]);
  return (
    <>
      <PageHeader title={t("mandi")} subtitle="List recorded harvest for verified buyers, negotiate, and fulfil orders."
        actions={<Button onClick={() => setCreating("")}><Plus className="h-4 w-4" /> New listing</Button>} />
      <Tabs<Tab> value={tab} onChange={setTab} tabs={[{ value: "listings", label: "My listings" }, { value: "enquiries", label: "Buyer enquiries" }, { value: "orders", label: "Orders" }]} />
      {tab === "listings" && <MyListings />}
      {tab === "enquiries" && <EnquiriesList embedded />}
      {tab === "orders" && <OrdersList embedded />}
      {creating !== null && <ListingForm initialCycle={creating} onClose={() => setCreating(null)} />}
    </>
  );
}

function MyListings() {
  const qc = useQueryClient();
  const [err, setErr] = useState<string | null>(null);
  const [editing, setEditing] = useState<Listing | null>(null);
  const q = useQuery({ queryKey: ["my-listings"], queryFn: async () => (await api.get("/marketplace/listings", { params: { mine: true, page_size: 100 } })).data });
  const update = useMutation({
    mutationFn: async ({ id, body }: { id: number; body: any }) => api.put(`/marketplace/listings/${id}`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-listings"] }),
    onError: (e) => setErr(errorMessage(e)),
  });
  const deactivate = useMutation({
    mutationFn: async (id: number) => api.delete(`/marketplace/listings/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-listings"] }),
    onError: (e) => setErr(errorMessage(e)),
  });
  return (
    <Card>
      {err && <div className="mb-3"><Alert tone="error">{err}</Alert></div>}
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {!q.data?.items?.length ? (
          <EmptyState title="You have no listings yet.">Record a harvest on a crop cycle, then create a listing from the available quantity.</EmptyState>
        ) : (
          <Table head={["Listing", "Price", "Total", "Reserved", "Dispatched", "Sold", "Remaining", "Status", ""]}>
            {q.data.items.map((l: Listing) => (
              <tr key={l.id}>
                <Td><span className="font-medium">{l.title}</span><span className="block text-xs text-earth-600">{l.commodity}{l.quality_grade ? ` · Grade ${l.quality_grade}` : ""}{l.is_advance_sale ? " · Advance sale" : ""}</span></Td>
                <Td>{money(l.expected_price)}/{l.price_unit}</Td>
                <Td>{qty(l.quantity_total, l.unit)}</Td>
                <Td>{qty(l.quantity_reserved, l.unit)}</Td>
                <Td>{qty(l.quantity_dispatched, l.unit)}</Td>
                <Td>{qty(l.quantity_sold, l.unit)}</Td>
                <Td>{qty(l.quantity_remaining, l.unit)}</Td>
                <Td><StatusBadge status={l.status} /></Td>
                <Td className="space-x-1 text-right">
                  {!["deactivated", "removed_by_moderator"].includes(l.status) && (
                    <>
                      <Button size="sm" variant="secondary" onClick={() => setEditing(l)}>Edit</Button>
                      {l.status === "active" && <Button size="sm" variant="ghost" onClick={() => update.mutate({ id: l.id, body: { status: "paused" } })}>Pause</Button>}
                      {["paused", "draft"].includes(l.status) && <Button size="sm" variant="ghost" onClick={() => update.mutate({ id: l.id, body: { status: "active" } })}>Publish</Button>}
                      <Button size="sm" variant="ghost" onClick={() => window.confirm("Deactivate this listing? Open enquiries will be closed; existing orders continue.") && deactivate.mutate(l.id)}>Deactivate</Button>
                    </>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </QueryState>
      <Modal open={!!editing} onClose={() => setEditing(null)} title="Edit listing">
        {editing && <EditListing l={editing} onDone={() => { setEditing(null); qc.invalidateQueries({ queryKey: ["my-listings"] }); }} />}
      </Modal>
    </Card>
  );
}

function EditListing({ l, onDone }: { l: Listing; onDone: () => void }) {
  const [v, setV] = useState({ title: l.title, quantity_total: String(l.quantity_total), expected_price: String(l.expected_price), quality_grade: l.quality_grade ?? "", description: l.description ?? "" });
  const [err, setErr] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: async () => api.put(`/marketplace/listings/${l.id}`, { title: v.title, quantity_total: Number(v.quantity_total), expected_price: Number(v.expected_price), quality_grade: v.quality_grade || undefined, description: v.description || undefined }),
    onSuccess: onDone,
    onError: (e) => setErr(errorMessage(e)),
  });
  return (
    <div className="space-y-3">
      {err && <Alert tone="error">{err}</Alert>}
      <Field label="Title"><Input value={v.title} onChange={(e) => setV({ ...v, title: e.target.value })} /></Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label={`Total quantity (${l.unit})`} hint="Cannot go below quantity committed to orders"><Input type="number" value={v.quantity_total} onChange={(e) => setV({ ...v, quantity_total: e.target.value })} /></Field>
        <Field label={`Price per ${l.price_unit} (Rs)`}><Input type="number" value={v.expected_price} onChange={(e) => setV({ ...v, expected_price: e.target.value })} /></Field>
      </div>
      <Field label="Quality grade"><Input value={v.quality_grade} onChange={(e) => setV({ ...v, quality_grade: e.target.value })} /></Field>
      <Field label="Description"><Textarea value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} /></Field>
      <div className="flex justify-end"><Button loading={save.isPending} onClick={() => save.mutate()}>Save</Button></div>
    </div>
  );
}

function ListingForm({ initialCycle, onClose }: { initialCycle: string; onClose: () => void }) {
  const qc = useQueryClient();
  const cycles = useCycles({ status: "active,harvested" });
  const [cycleId, setCycleId] = useState(initialCycle);
  const [f, setF] = useState({ title: "", variety: "", quantity_total: "", unit: "quintal", min_order_quantity: "", expected_price: "", price_unit: "quintal", quality_grade: "", harvest_date: "", description: "", is_advance_sale: false, publish: true });
  const [images, setImages] = useState<{ id: number; name: string }[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const avail = useQuery({ queryKey: ["availability", Number(cycleId)], queryFn: async () => (await api.get(`/crop-cycles/${cycleId}/availability`)).data, enabled: !!cycleId });
  const cycle = cycles.data?.find((c) => String(c.id) === cycleId);
  useEffect(() => {
    if (cycle && !f.title) setF((x) => ({ ...x, title: `${cycle.crop_name}${cycle.variety_name ? " " + cycle.variety_name : ""} from ${cycle.farm_name}` }));
  }, [cycle]); // eslint-disable-line react-hooks/exhaustive-deps

  const upload = async (file: File) => {
    const fd = new FormData();
    fd.append("purpose", "listing_image");
    fd.append("file", file);
    try {
      const { data } = await api.post("/files", fd);
      setImages((i) => [...i, { id: data.id, name: data.original_name }]);
    } catch (e) {
      setErr(errorMessage(e));
    }
  };
  const create = useMutation({
    mutationFn: async () =>
      api.post("/marketplace/listings", {
        crop_cycle_id: Number(cycleId),
        title: f.title,
        variety: f.variety || undefined,
        description: f.description || undefined,
        quantity_total: Number(f.quantity_total),
        unit: f.unit,
        min_order_quantity: f.min_order_quantity ? Number(f.min_order_quantity) : undefined,
        expected_price: Number(f.expected_price),
        price_unit: f.price_unit,
        quality_grade: f.quality_grade || undefined,
        harvest_date: f.harvest_date || undefined,
        is_advance_sale: f.is_advance_sale,
        image_file_ids: images.map((i) => i.id),
        publish: f.publish,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["my-listings"] });
      qc.invalidateQueries({ queryKey: ["availability"] });
      onClose();
    },
    onError: (e) => setErr(errorMessage(e)),
  });

  return (
    <Modal open onClose={onClose} title="New produce listing" wide>
      <div className="space-y-4">
        {err && <Alert tone="error">{err}</Alert>}
        <Field label="Crop cycle" required>
          <Select value={cycleId} onChange={(e) => setCycleId(e.target.value)} placeholder="Select a sown or harvested crop" options={(cycles.data || []).map((c) => ({ value: c.id, label: `${c.crop_name} (${c.farm_name}) — ${c.status}` }))} />
        </Field>
        {avail.data && (
          <Alert tone={avail.data.available_kg > 0 ? "info" : "warning"}>
            Available to list from recorded harvest: <strong>{qty(avail.data.available_kg, "kg")}</strong> (harvested {qty(avail.data.harvested_kg, "kg")}, already listed {qty(avail.data.listed_kg, "kg")}, sold off-platform {qty(avail.data.sold_off_platform_kg, "kg")}, losses {qty(avail.data.losses_kg, "kg")}).
            {avail.data.available_kg <= 0 && " Record a harvest first, or use an advance-sale listing based on your estimated yield."}
          </Alert>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Title" required><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
          <Field label="Variety"><Input value={f.variety} onChange={(e) => setF({ ...f, variety: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Quantity" required><Input type="number" value={f.quantity_total} onChange={(e) => setF({ ...f, quantity_total: e.target.value })} /></Field>
            <Field label="Unit"><Select value={f.unit} onChange={(e) => setF({ ...f, unit: e.target.value })} options={MASS_UNITS} /></Field>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Expected price (Rs)" required><Input type="number" value={f.expected_price} onChange={(e) => setF({ ...f, expected_price: e.target.value })} /></Field>
            <Field label="Per"><Select value={f.price_unit} onChange={(e) => setF({ ...f, price_unit: e.target.value })} options={MASS_UNITS} /></Field>
          </div>
          <Field label={`Minimum order (${f.unit})`}><Input type="number" value={f.min_order_quantity} onChange={(e) => setF({ ...f, min_order_quantity: e.target.value })} /></Field>
          <Field label="Quality / grade"><Input value={f.quality_grade} onChange={(e) => setF({ ...f, quality_grade: e.target.value })} /></Field>
          <Field label="Harvest date"><Input type="date" value={f.harvest_date} onChange={(e) => setF({ ...f, harvest_date: e.target.value })} /></Field>
          <Field label="Photos">
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-cream-200 px-3 py-2 text-sm text-earth-700 hover:bg-cream-50">
              <ImagePlus className="h-4 w-4" /> Add photo
              <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
            </label>
            <div className="mt-2 flex flex-wrap gap-2">{images.map((i) => <img key={i.id} src={fileUrl(i.id)} alt={i.name} className="h-14 w-14 rounded-lg object-cover" />)}</div>
          </Field>
        </div>
        <Field label="Description"><Textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <div className="flex flex-wrap gap-6 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" checked={f.is_advance_sale} onChange={(e) => setF({ ...f, is_advance_sale: e.target.checked })} /> Advance sale (before harvest, limited to your estimated yield)</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={f.publish} onChange={(e) => setF({ ...f, publish: e.target.checked })} /> Publish now</label>
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button loading={create.isPending} disabled={!cycleId || !f.title || !f.quantity_total || !f.expected_price} onClick={() => { setErr(null); create.mutate(); }}>Create listing</Button>
        </div>
        {cycle && <p className="text-xs text-earth-500">Location is taken from the farm record. Harvest {date(f.harvest_date || null)}.</p>}
      </div>
    </Modal>
  );
}
