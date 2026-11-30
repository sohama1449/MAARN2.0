import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp, LocateFixed } from "lucide-react";
import { api, errorMessage, fileUrl } from "../../lib/api";
import type { Farm } from "../../lib/types";
import { clean, date, label, num } from "../../lib/format";
import { DynamicForm, RecordManager } from "../../components/RecordManager";
import { Alert, Button, Card, Field, Modal, PageHeader, QueryState, StatusBadge, Table, Tabs, Td, Textarea } from "../../components/ui";
import { FARM_FIELDS } from "./farmForm";
import { useGeolocation } from "./Farms";

type Tab = "overview" | "soil" | "documents" | "boundary" | "history";

export default function FarmDetail() {
  const { id } = useParams();
  const farmId = Number(id);
  const qc = useQueryClient();
  const nav = useNavigate();
  const [tab, setTab] = useState<Tab>("overview");
  const [editing, setEditing] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const geo = useGeolocation();
  const farm = useQuery({ queryKey: ["farm", farmId], queryFn: async () => (await api.get<Farm>(`/farms/${farmId}`)).data });

  const remove = useMutation({
    mutationFn: async () => (await api.delete(`/farms/${farmId}`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["farms"] });
      nav("/farmer/farms");
    },
    onError: (e) => setErr(errorMessage(e)),
  });

  return (
    <QueryState isLoading={farm.isLoading} error={farm.error} onRetry={() => farm.refetch()}>
      {farm.data && (
        <>
          <PageHeader
            title={farm.data.name}
            subtitle={`${farm.data.village}, ${farm.data.district}, ${farm.data.state} · ${num(farm.data.area)} ${farm.data.area_unit}`}
            actions={
              <>
                <Button variant="secondary" onClick={() => setEditing(true)}>Edit farm</Button>
                <Link to={`/farmer/crops?new=1&farm=${farmId}`}><Button>Start crop cycle</Button></Link>
                <Button variant="danger" onClick={() => window.confirm("Delete or archive this farm?") && remove.mutate()} loading={remove.isPending}>Delete</Button>
              </>
            }
          />
          {err && <div className="mb-4"><Alert tone="error">{err}</Alert></div>}
          <Tabs<Tab>
            value={tab}
            onChange={setTab}
            tabs={[
              { value: "overview", label: "Overview" },
              { value: "soil", label: "Soil tests" },
              { value: "documents", label: "Documents" },
              { value: "boundary", label: "Boundary" },
              { value: "history", label: "History" },
            ]}
          />
          {tab === "overview" && <Overview farm={farm.data} />}
          {tab === "soil" && <SoilTab farmId={farmId} />}
          {tab === "documents" && <Documents farmId={farmId} />}
          {tab === "boundary" && <Boundary farmId={farmId} />}
          {tab === "history" && <History farmId={farmId} />}
          <Modal open={editing} onClose={() => setEditing(false)} title="Edit farm" wide>
            <div className="mb-3 flex items-center gap-2">
              <Button size="sm" variant="secondary" onClick={geo.locate}><LocateFixed className="h-4 w-4" /> Use my location</Button>
              {geo.error && <span className="text-xs text-red-700">{geo.error}</span>}
            </div>
            <DynamicForm
              key={geo.coords ? `${geo.coords.latitude}` : "base"}
              fields={FARM_FIELDS}
              defaults={{ ...farm.data, ...(geo.coords || {}) }}
              onCancel={() => setEditing(false)}
              onSubmit={async (v) => {
                const body: Record<string, any> = clean(v);
                if (body.latitude === undefined || body.longitude === undefined) {
                  body.latitude = null;
                  body.longitude = null;
                }
                await api.put(`/farms/${farmId}`, body);
                setEditing(false);
                qc.invalidateQueries({ queryKey: ["farm", farmId] });
                qc.invalidateQueries({ queryKey: ["farms"] });
              }}
            />
          </Modal>
        </>
      )}
    </QueryState>
  );
}

function Overview({ farm }: { farm: Farm }) {
  const rows: [string, string][] = [
    ["Coordinates", farm.latitude !== null ? `${farm.latitude}, ${farm.longitude}` : "Not provided"],
    ["Ownership", label(farm.ownership_type)],
    ["Lease end", date(farm.lease_end_date)],
    ["Soil type", farm.soil_type ?? "Not provided"],
    ["Irrigation", farm.irrigation_available ? "Available" : "Not available"],
    ["Open crop cycles", String(farm.active_crop_cycles)],
    ["Address", farm.address ?? "Not provided"],
    ["Notes", farm.notes ?? "—"],
  ];
  return (
    <Card>
      <dl className="grid gap-3 sm:grid-cols-2">
        {rows.map(([k, v]) => (
          <div key={k}>
            <dt className="text-xs uppercase tracking-wide text-earth-600">{k}</dt>
            <dd className="text-sm text-forest-900">{v}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function SoilTab({ farmId }: { farmId: number }) {
  const reports = useQuery({ queryKey: ["soil", farmId], queryFn: async () => (await api.get(`/soil-reports`, { params: { farm_id: farmId } })).data as any[] });
  const latest = reports.data?.[0];
  return (
    <div className="space-y-6">
      <RecordManager<any>
        title="Soil test reports"
        queryKey={["soil", farmId]}
        listUrl="/soil-reports"
        listParams={{ farm_id: farmId }}
        createUrl="/soil-reports"
        itemUrl={(id) => `/soil-reports/${id}`}
        fixed={{ farm_id: farmId }}
        emptyText="No soil tests recorded. Enter values from your Soil Health Card or lab report."
        addLabel="Add soil test"
        fields={[
          { name: "tested_on", label: "Testing date", type: "date", required: true },
          { name: "laboratory", label: "Laboratory" },
          { name: "sample_label", label: "Sample label" },
          { name: "ph", label: "pH", type: "number", min: 0, max: 14 },
          { name: "nitrogen_kg_ha", label: "Available N (kg/ha)", type: "number", min: 0 },
          { name: "phosphorus_kg_ha", label: "Available P (kg/ha)", type: "number", min: 0 },
          { name: "potassium_kg_ha", label: "Available K (kg/ha)", type: "number", min: 0 },
          { name: "organic_carbon_pct", label: "Organic carbon (%)", type: "number", min: 0, max: 20 },
          { name: "ec_ds_m", label: "EC (dS/m)", type: "number", min: 0 },
          { name: "texture", label: "Texture" },
          { name: "notes", label: "Notes", type: "textarea" },
        ]}
        columns={[
          { label: "Tested", render: (r) => date(r.tested_on) },
          { label: "Lab", render: (r) => r.laboratory ?? "—" },
          { label: "pH", render: (r) => num(r.ph) },
          { label: "N", render: (r) => num(r.nitrogen_kg_ha) },
          { label: "P", render: (r) => num(r.phosphorus_kg_ha) },
          { label: "K", render: (r) => num(r.potassium_kg_ha) },
          { label: "OC %", render: (r) => num(r.organic_carbon_pct) },
        ]}
      />
      {latest?.interpretation && (
        <Card title={`Interpretation of test dated ${date(latest.tested_on)}`}>
          <Table head={["Parameter", "Value", "Status"]}>
            {latest.interpretation.results.map((r: any) => (
              <tr key={r.parameter}>
                <Td>{r.label}</Td>
                <Td>{r.value === null ? "Not provided" : num(r.value)}</Td>
                <Td>{r.status === "Not provided" ? <span className="text-earth-500">Not provided</span> : <StatusBadge status={r.status} />}</Td>
              </tr>
            ))}
          </Table>
          <p className="mt-3 text-xs text-earth-600">
            {latest.interpretation.method} Source: <a className="underline" href={latest.interpretation.source.url} target="_blank" rel="noreferrer">{latest.interpretation.source.publisher}</a>
          </p>
        </Card>
      )}
    </div>
  );
}

function Documents({ farmId }: { farmId: number }) {
  const qc = useQueryClient();
  const docs = useQuery({ queryKey: ["farm-docs", farmId], queryFn: async () => (await api.get(`/files`, { params: { purpose: "farm_document", related_id: farmId } })).data as any[] });
  const [file, setFile] = useState<File | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const upload = useMutation({
    mutationFn: async () => {
      const fd = new FormData();
      fd.append("purpose", "farm_document");
      fd.append("related_id", String(farmId));
      fd.append("file", file as File);
      return api.post("/files", fd);
    },
    onSuccess: () => {
      setFile(null);
      qc.invalidateQueries({ queryKey: ["farm-docs", farmId] });
    },
    onError: (e) => setErr(errorMessage(e)),
  });
  return (
    <Card title="Farm documents" actions={
      <div className="flex items-center gap-2">
        <input type="file" accept="application/pdf,image/jpeg,image/png,image/webp" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-sm" />
        <Button size="sm" disabled={!file} loading={upload.isPending} onClick={() => { setErr(null); upload.mutate(); }}><FileUp className="h-4 w-4" /> Upload</Button>
      </div>
    }>
      {err && <Alert tone="error">{err}</Alert>}
      <QueryState isLoading={docs.isLoading} error={docs.error}>
        {!docs.data?.length ? <p className="text-sm text-earth-600">No documents uploaded (land records, lease agreements, lab reports). PDF or images up to the configured size limit.</p> : (
          <ul className="divide-y divide-cream-100 text-sm">
            {docs.data.map((d) => (
              <li key={d.id} className="flex items-center justify-between py-2">
                <a href={fileUrl(d.id)} target="_blank" rel="noreferrer" className="text-forest-700 hover:underline">{d.original_name}</a>
                <span className="flex items-center gap-3 text-earth-600">{date(d.created_at)}
                  <button className="text-red-700 hover:underline" onClick={async () => { if (window.confirm("Delete document?")) { await api.delete(`/files/${d.id}`); qc.invalidateQueries({ queryKey: ["farm-docs", farmId] }); } }}>Delete</button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </QueryState>
    </Card>
  );
}

function Boundary({ farmId }: { farmId: number }) {
  const qc = useQueryClient();
  const b = useQuery({ queryKey: ["boundary", farmId], queryFn: async () => (await api.get(`/farms/${farmId}/boundary`)).data });
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: async () => {
      let geojson: any;
      try {
        geojson = JSON.parse(text);
      } catch {
        throw new Error("Paste valid GeoJSON (a Polygon).");
      }
      if (geojson.type === "Feature") geojson = geojson.geometry;
      return (await api.put(`/farms/${farmId}/boundary`, { geojson })).data;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["boundary", farmId] }),
    onError: (e: any) => setErr(e?.response ? errorMessage(e) : e.message),
  });
  return (
    <Card title="Farm boundary">
      <QueryState isLoading={b.isLoading} error={b.error}>
        {b.data?.geojson ? (
          <Alert tone="success">Boundary saved. Area computed from the polygon: {num(b.data.computed_area_hectares, 4)} ha.</Alert>
        ) : (
          <p className="mb-3 text-sm text-earth-600">No boundary recorded. Draw your plot in a mapping tool (e.g. geojson.io), export GeoJSON and paste the Polygon here.</p>
        )}
        <div className="mt-3 space-y-3">
          {err && <Alert tone="error">{err}</Alert>}
          <Field label="GeoJSON Polygon"><Textarea rows={6} value={text} onChange={(e) => setText(e.target.value)} placeholder='{"type":"Polygon","coordinates":[[[74.58,18.15],[74.59,18.15],[74.59,18.16],[74.58,18.15]]]}' /></Field>
          <Button onClick={() => { setErr(null); save.mutate(); }} loading={save.isPending} disabled={!text.trim()}>Save boundary</Button>
        </div>
      </QueryState>
    </Card>
  );
}

function History({ farmId }: { farmId: number }) {
  const h = useQuery({ queryKey: ["farm-history", farmId], queryFn: async () => (await api.get(`/farms/${farmId}/history`)).data });
  return (
    <QueryState isLoading={h.isLoading} error={h.error}>
      {h.data && (
        <Card title="Crop history">
          {!h.data.crop_cycles.length ? <p className="text-sm text-earth-600">No crop cycles on this farm yet.</p> : (
            <Table head={["Crop", "Season", "Sown", "Status", "Closed"]}>
              {h.data.crop_cycles.map((c: any) => (
                <tr key={c.id}>
                  <Td><Link to={`/farmer/crops/${c.id}`} className="text-forest-700 hover:underline">{c.crop_name}</Link></Td>
                  <Td>{label(c.season)} {c.season_year ?? ""}</Td>
                  <Td>{date(c.sowing_date)}</Td>
                  <Td><StatusBadge status={c.status} /></Td>
                  <Td>{date(c.closed_at)}</Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      )}
    </QueryState>
  );
}

