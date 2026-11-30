import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CheckCircle2, Circle } from "lucide-react";
import { api, errorMessage } from "../../lib/api";
import type { CropCycle } from "../../lib/types";
import { clean, date, label, money, NA, num, qty, todayISO } from "../../lib/format";
import { EXPENSE_CATEGORIES, MASS_UNITS, OBSERVATION_TYPES, SEVERITIES } from "../../lib/hooks";
import { DynamicForm, RecordManager } from "../../components/RecordManager";
import { Alert, Button, Card, Field, Input, Modal, PageHeader, QueryState, Stat, StatusBadge, Tabs, Textarea } from "../../components/ui";

type Tab = "overview" | "irrigation" | "fertilizer" | "observations" | "harvest" | "post" | "expenses" | "sales" | "economics";

export default function CropCycleDetail() {
  const { id } = useParams();
  const cid = Number(id);
  const [tab, setTab] = useState<Tab>("overview");
  const q = useQuery({ queryKey: ["crop-cycle", cid], queryFn: async () => (await api.get<CropCycle>(`/crop-cycles/${cid}`)).data });
  const c = q.data;
  const closed = c?.status === "closed";
  const inv = [["crop-cycle", cid], ["economics", cid], ["availability", cid], ["dashboard"]];

  return (
    <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
      {c && (
        <>
          <PageHeader
            title={`${c.crop_name}${c.variety_name ? " · " + c.variety_name : ""}`}
            subtitle={<>{c.farm_name} · {num(c.area)} {c.area_unit} · {label(c.season)} {c.season_year ?? ""} · <StatusBadge status={c.status} /></>}
            actions={<Link to={`/farmer/analysis?cycle=${cid}&farm=${c.farm_id}`}><Button variant="secondary">Analyse this crop</Button></Link>}
          />
          {closed && <div className="mb-4"><Alert tone="info" title="This crop cycle is closed">Its full history is retained and read-only. Closed on {date(c.closed_at)}.</Alert></div>}
          <Tabs<Tab>
            value={tab}
            onChange={setTab}
            tabs={[
              { value: "overview", label: "Overview & stages" },
              { value: "irrigation", label: "Irrigation" },
              { value: "fertilizer", label: "Fertilizer" },
              { value: "observations", label: "Observations" },
              { value: "harvest", label: "Harvest" },
              { value: "post", label: "Post-harvest" },
              { value: "expenses", label: "Expenses" },
              { value: "sales", label: "Sales" },
              { value: "economics", label: "Economics & closure" },
            ]}
          />
          {tab === "overview" && <Overview c={c} readOnly={closed} />}
          {tab === "irrigation" && (
            <RecordManager<any>
              title="Irrigation records" queryKey={["irrigation", cid]} listUrl="/irrigation" listParams={{ crop_cycle_id: cid }}
              createUrl="/irrigation" itemUrl={(i) => `/irrigation/${i}`} fixed={{ crop_cycle_id: cid }} readOnly={closed} invalidate={inv}
              emptyText="No irrigation recorded for this crop." addLabel="Record irrigation"
              fields={[
                { name: "irrigated_on", label: "Date", type: "date", required: true, defaultValue: todayISO() },
                { name: "method", label: "Method", required: true, hint: "drip, sprinkler, flood, furrow…" },
                { name: "water_quantity", label: "Water quantity (if measured)", type: "number", min: 0 },
                { name: "water_unit", label: "Water unit", type: "select", options: [{ value: "litres", label: "Litres" }, { value: "m3", label: "m³" }, { value: "mm", label: "mm" }] },
                { name: "duration_minutes", label: "Duration (minutes)", type: "number", min: 1 },
                { name: "field_section", label: "Field / section" },
                { name: "cost", label: "Cost (Rs)", type: "number", min: 0, hint: "Recorded automatically as an irrigation expense" },
                { name: "notes", label: "Notes", type: "textarea" },
              ]}
              columns={[
                { label: "Date", render: (r) => date(r.irrigated_on) },
                { label: "Method", render: (r) => r.method },
                { label: "Water", render: (r) => (r.water_quantity ? `${num(r.water_quantity)} ${r.water_unit ?? ""}` : "Not measured") },
                { label: "Duration", render: (r) => (r.duration_minutes ? `${r.duration_minutes} min` : "—") },
                { label: "Cost", render: (r) => money(r.cost) },
              ]}
            />
          )}
          {tab === "fertilizer" && <FertilizerTab cid={cid} readOnly={closed} inv={inv} />}
          {tab === "observations" && (
            <RecordManager<any>
              title="Field observations" queryKey={["observations", cid]} listUrl="/observations" listParams={{ crop_cycle_id: cid }}
              createUrl="/observations" itemUrl={(i) => `/observations/${i}`} fixed={{ crop_cycle_id: cid }} readOnly={closed}
              emptyText="No observations yet. Record plant condition, pest sightings and disease symptoms." addLabel="Add observation"
              toDefaults={(r) => ({ ...r, image_file_ids: undefined })}
              fields={[
                { name: "observed_on", label: "Date", type: "date", required: true, defaultValue: todayISO() },
                { name: "observation_type", label: "Type", type: "select", required: true, options: OBSERVATION_TYPES },
                { name: "stage", label: "Crop stage", type: "select", options: (c.growth_stages || []).map((s) => ({ value: s, label: s })) },
                { name: "plant_condition", label: "Plant condition", hint: "e.g. healthy, stressed, wilting" },
                { name: "pest_or_disease_name", label: "Pest / disease (if known)" },
                { name: "severity", label: "Severity", type: "select", options: SEVERITIES },
                { name: "affected_area_pct", label: "Affected area (%)", type: "number", min: 0, max: 100 },
                { name: "treatment", label: "Treatment applied", type: "textarea" },
                { name: "treatment_date", label: "Treatment date", type: "date" },
                { name: "symptoms", label: "Symptoms", type: "textarea" },
                { name: "notes", label: "Notes", type: "textarea" },
              ]}
              columns={[
                { label: "Date", render: (r) => date(r.observed_on) },
                { label: "Type", render: (r) => label(r.observation_type) },
                { label: "Name", render: (r) => r.pest_or_disease_name ?? "—" },
                { label: "Severity", render: (r) => <StatusBadge status={r.severity} /> },
                { label: "Area", render: (r) => (r.affected_area_pct !== null ? `${r.affected_area_pct}%` : "—") },
                { label: "AI screening", render: (r) => (r.ai_screening ? `Uncertainty: ${r.ai_screening.uncertainty ?? "?"}` : "—") },
              ]}
            />
          )}
          {tab === "harvest" && <HarvestTab cid={cid} c={c} readOnly={closed} inv={inv} />}
          {tab === "post" && (
            <RecordManager<any>
              title="Storage, losses, packaging, transport & processing" queryKey={["storage", cid]} listUrl="/storage-records" listParams={{ crop_cycle_id: cid }}
              createUrl="/storage-records" itemUrl={(i) => `/storage-records/${i}`} fixed={{ crop_cycle_id: cid }} readOnly={closed} allowEdit={false} invalidate={inv}
              emptyText="No post-harvest records yet." addLabel="Add record"
              fields={[
                { name: "record_type", label: "Record type", type: "select", required: true, options: ["storage", "loss", "packaging", "transport", "processing"].map((v) => ({ value: v, label: label(v) })) },
                { name: "recorded_on", label: "Date", type: "date", required: true, defaultValue: todayISO() },
                { name: "location", label: "Location" },
                { name: "quantity", label: "Quantity", type: "number", min: 0, hint: "Required for losses" },
                { name: "unit", label: "Unit", type: "select", options: MASS_UNITS },
                { name: "cost", label: "Cost (Rs)", type: "number", min: 0 },
                { name: "quality_observation", label: "Quality observation", type: "textarea" },
                { name: "notes", label: "Notes", type: "textarea" },
              ]}
              columns={[
                { label: "Date", render: (r) => date(r.recorded_on) },
                { label: "Type", render: (r) => label(r.record_type) },
                { label: "Location", render: (r) => r.location ?? "—" },
                { label: "Quantity", render: (r) => qty(r.quantity, r.unit) },
                { label: "Cost", render: (r) => money(r.cost) },
              ]}
            />
          )}
          {tab === "expenses" && (
            <RecordManager<any>
              title="Expenses (planned and actual)" queryKey={["expenses", cid]} listUrl="/expenses" listParams={{ crop_cycle_id: cid }}
              createUrl="/expenses" itemUrl={(i) => `/expenses/${i}`} fixed={{ crop_cycle_id: cid, farm_id: c.farm_id }} readOnly={closed} invalidate={inv}
              emptyText="No expenses recorded for this crop." addLabel="Add expense"
              fields={[
                { name: "kind", label: "Planned or actual", type: "select", required: true, options: [{ value: "actual", label: "Actual (spent)" }, { value: "planned", label: "Planned (budget)" }], defaultValue: "actual" },
                { name: "category", label: "Category", type: "select", required: true, options: EXPENSE_CATEGORIES },
                { name: "description", label: "Description", required: true },
                { name: "amount", label: "Amount (Rs)", type: "number", required: true, min: 0 },
                { name: "incurred_on", label: "Date", type: "date", required: true, defaultValue: todayISO() },
                { name: "vendor", label: "Vendor / paid to" },
              ]}
              columns={[
                { label: "Date", render: (r) => date(r.incurred_on) },
                { label: "Kind", render: (r) => <StatusBadge status={r.kind === "actual" ? "done" : "planned"} /> },
                { label: "Category", render: (r) => label(r.category) },
                { label: "Description", render: (r) => r.description },
                { label: "Amount", render: (r) => money(r.amount) },
                { label: "Source", render: (r) => (r.source === "manual" ? "Manual" : `Auto: ${label(r.source)}`) },
              ]}
            />
          )}
          {tab === "sales" && (
            <RecordManager<any>
              title="Sales (off-platform and Digital Mandi)" queryKey={["sales", cid]} listUrl="/sales" listParams={{ crop_cycle_id: cid }}
              createUrl="/sales" itemUrl={(i) => `/sales/${i}`} fixed={{ crop_cycle_id: cid }} readOnly={closed} allowEdit={false} invalidate={inv}
              emptyText="No sales recorded. Digital Mandi orders appear here automatically when completed." addLabel="Record off-platform sale"
              fields={[
                { name: "sold_on", label: "Date", type: "date", required: true, defaultValue: todayISO() },
                { name: "quantity", label: "Quantity", type: "number", required: true, min: 0.001 },
                { name: "unit", label: "Unit", type: "select", required: true, options: MASS_UNITS },
                { name: "price_per_unit", label: "Price per unit (Rs)", type: "number", required: true, min: 0 },
                { name: "buyer_name", label: "Buyer" },
                { name: "channel", label: "Channel", type: "select", options: ["off_platform", "apmc", "direct", "fpo", "other"].map((v) => ({ value: v, label: label(v) })), defaultValue: "apmc" },
                { name: "notes", label: "Notes", type: "textarea" },
              ]}
              columns={[
                { label: "Date", render: (r) => date(r.sold_on) },
                { label: "Quantity", render: (r) => qty(r.quantity, r.unit) },
                { label: "Price", render: (r) => `${money(r.price_per_unit)}/${r.unit}` },
                { label: "Value", render: (r) => money(r.quantity * r.price_per_unit) },
                { label: "Channel", render: (r) => label(r.channel) },
                { label: "Buyer", render: (r) => r.buyer_name ?? "—" },
              ]}
            />
          )}
          {tab === "economics" && <EconomicsTab c={c} />}
        </>
      )}
    </QueryState>
  );
}

function Overview({ c, readOnly }: { c: CropCycle; readOnly: boolean }) {
  const qc = useQueryClient();
  const [stage, setStage] = useState("");
  const [stageDate, setStageDate] = useState(todayISO());
  const [notes, setNotes] = useState("");
  const [editing, setEditing] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["crop-cycle", c.id] });
    qc.invalidateQueries({ queryKey: ["crop-cycles"] });
  };
  const stageMut = useMutation({
    mutationFn: async () => api.post(`/crop-cycles/${c.id}/stage`, { stage, observed_on: stageDate, notes: notes || undefined }),
    onSuccess: () => {
      setStage("");
      setNotes("");
      refresh();
    },
    onError: (e) => setErr(errorMessage(e)),
  });
  const reached = new Set(c.stage_events.map((e) => e.stage));
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Card title="Lifecycle timeline" className="lg:col-span-2">
        {!c.growth_stages.length && <p className="mb-3 text-sm text-earth-600">No growth stages defined for this crop. Add stages as the crop progresses.</p>}
        <ol className="space-y-3">
          {c.growth_stages.map((s) => {
            const ev = c.stage_events.filter((e) => e.stage === s).slice(-1)[0];
            return (
              <li key={s} className="flex items-start gap-3">
                {reached.has(s) ? <CheckCircle2 className="mt-0.5 h-5 w-5 text-leaf-600" /> : <Circle className="mt-0.5 h-5 w-5 text-cream-200" />}
                <div>
                  <p className={`font-medium ${c.current_stage === s ? "text-forest-800" : "text-forest-900"}`}>{s}{c.current_stage === s && " (current)"}</p>
                  <p className="text-xs text-earth-600">{ev ? `Recorded ${date(ev.observed_on)}${ev.notes ? ` — ${ev.notes}` : ""}` : "Not reached yet"}</p>
                </div>
              </li>
            );
          })}
        </ol>
        {!readOnly && (
          <div className="mt-5 grid gap-3 border-t border-cream-100 pt-4 sm:grid-cols-4">
            <Field label="Stage">
              <Input list="stages" value={stage} onChange={(e) => setStage(e.target.value)} placeholder="Select or type" />
              <datalist id="stages">{c.growth_stages.map((s) => <option key={s} value={s} />)}</datalist>
            </Field>
            <Field label="Observed on"><Input type="date" value={stageDate} onChange={(e) => setStageDate(e.target.value)} /></Field>
            <Field label="Notes"><Input value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
            <div className="flex items-end"><Button disabled={!stage.trim()} loading={stageMut.isPending} onClick={() => { setErr(null); stageMut.mutate(); }}>Update stage</Button></div>
          </div>
        )}
        {err && <div className="mt-3"><Alert tone="error">{err}</Alert></div>}
      </Card>
      <Card title="Planting details" actions={!readOnly && <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>Edit</Button>}>
        <dl className="space-y-2 text-sm">
          {[
            ["Planned sowing", date(c.planned_sowing_date)],
            ["Sowing date", date(c.sowing_date)],
            ["Expected harvest", date(c.expected_harvest_date)],
            ["Seed", c.seed_quantity ? `${num(c.seed_quantity)} ${c.seed_unit ?? ""}` : NA],
            ["Seed treatment", c.seed_treatment ?? NA],
            ["Planting method", c.planting_method ?? NA],
            ["Spacing", c.spacing ?? NA],
            ["Irrigation method", c.irrigation_method ?? NA],
            ["Harvest readiness", label(c.harvest_readiness)],
            ["Estimated yield (estimate)", c.estimated_yield ? qty(c.estimated_yield, c.estimated_yield_unit) : NA],
            ["Expected price (estimate)", c.expected_price_per_unit ? `${money(c.expected_price_per_unit)}/${c.expected_price_unit}` : NA],
          ].map(([k, v]) => (
            <div key={k} className="flex justify-between gap-3"><dt className="text-earth-600">{k}</dt><dd className="text-right">{v}</dd></div>
          ))}
        </dl>
      </Card>
      <Modal open={editing} onClose={() => setEditing(false)} title="Edit planting details" wide>
        <DynamicForm
          defaults={c as any}
          onCancel={() => setEditing(false)}
          fields={[
            { name: "variety_name", label: "Variety" },
            { name: "planned_sowing_date", label: "Planned sowing date", type: "date" },
            { name: "sowing_date", label: "Actual sowing date", type: "date", hint: "Recording this marks the crop active" },
            { name: "expected_harvest_date", label: "Expected harvest date", type: "date" },
            { name: "seed_quantity", label: "Seed quantity", type: "number", min: 0 },
            { name: "seed_unit", label: "Seed unit", hint: "kg, packets…" },
            { name: "planting_method", label: "Planting method" },
            { name: "spacing", label: "Spacing" },
            { name: "irrigation_method", label: "Irrigation method" },
            { name: "harvest_readiness", label: "Harvest readiness", type: "select", options: ["not_ready", "approaching", "ready", "harvested"].map((v) => ({ value: v, label: label(v) })) },
            { name: "estimated_yield", label: "Estimated yield", type: "number", min: 0 },
            { name: "estimated_yield_unit", label: "Yield unit", type: "select", options: MASS_UNITS },
            { name: "expected_price_per_unit", label: "Expected price (Rs)", type: "number", min: 0 },
            { name: "expected_price_unit", label: "Price per", type: "select", options: MASS_UNITS },
            { name: "status", label: "Status", type: "select", options: ["planned", "active", "harvested", "abandoned"].map((v) => ({ value: v, label: label(v) })) },
            { name: "seed_treatment", label: "Seed treatment", type: "textarea" },
            { name: "field_preparation", label: "Field preparation", type: "textarea" },
            { name: "notes", label: "Notes", type: "textarea" },
          ]}
          onSubmit={async (v) => {
            await api.put(`/crop-cycles/${c.id}`, clean(v));
            setEditing(false);
            refresh();
          }}
        />
      </Modal>
    </div>
  );
}

function FertilizerTab({ cid, readOnly, inv }: { cid: number; readOnly: boolean; inv: unknown[][] }) {
  const items = useQuery({ queryKey: ["inventory-items"], queryFn: async () => (await api.get("/inventory/items")).data as any[] });
  return (
    <RecordManager<any>
      title="Fertilizer and nutrient applications" queryKey={["fertilizer", cid]} listUrl="/fertilizer-applications" listParams={{ crop_cycle_id: cid }}
      createUrl="/fertilizer-applications" itemUrl={(i) => `/fertilizer-applications/${i}`} fixed={{ crop_cycle_id: cid }} readOnly={readOnly}
      allowEdit={false} invalidate={[...inv, ["inventory-items"]]}
      emptyText="No fertilizer applications recorded." addLabel="Record application"
      fields={[
        { name: "input_item_id", label: "From inventory (optional)", type: "select", options: (items.data || []).filter((i) => ["fertilizer", "organic_manure"].includes(i.category)).map((i) => ({ value: i.id, label: `${i.name} (${num(i.quantity_on_hand)} ${i.unit} in stock)` })), hint: "Deducts the quantity from inventory" },
        { name: "product_name", label: "Product", required: true },
        { name: "nutrient_composition", label: "Nutrient composition", hint: "e.g. N-P-K 10-26-26" },
        { name: "quantity", label: "Quantity", type: "number", required: true, min: 0.001 },
        { name: "unit", label: "Unit", required: true, hint: "Must match the inventory unit when using inventory" },
        { name: "applied_on", label: "Application date", type: "date", required: true, defaultValue: todayISO() },
        { name: "method", label: "Method", hint: "basal, top dressing, fertigation, foliar…" },
        { name: "cost", label: "Cost (Rs)", type: "number", min: 0, hint: "Leave blank if already recorded as a purchase" },
        { name: "notes", label: "Field notes", type: "textarea" },
      ]}
      columns={[
        { label: "Date", render: (r) => date(r.applied_on) },
        { label: "Product", render: (r) => r.product_name },
        { label: "Composition", render: (r) => r.nutrient_composition ?? "—" },
        { label: "Quantity", render: (r) => `${num(r.quantity)} ${r.unit}` },
        { label: "Method", render: (r) => r.method ?? "—" },
        { label: "Cost", render: (r) => money(r.cost) },
      ]}
    />
  );
}

function HarvestTab({ cid, c, readOnly, inv }: { cid: number; c: CropCycle; readOnly: boolean; inv: unknown[][] }) {
  const avail = useQuery({ queryKey: ["availability", cid], queryFn: async () => (await api.get(`/crop-cycles/${cid}/availability`)).data });
  return (
    <div className="space-y-6">
      {avail.data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <Stat label="Harvested" value={qty(avail.data.harvested_kg, "kg")} />
          <Stat label="Losses" value={qty(avail.data.losses_kg, "kg")} />
          <Stat label="Sold off-platform" value={qty(avail.data.sold_off_platform_kg, "kg")} />
          <Stat label="Listed on Mandi" value={qty(avail.data.listed_kg, "kg")} />
          <Stat label="Available to list" value={qty(avail.data.available_kg, "kg")} />
        </div>
      )}
      <RecordManager<any>
        title="Harvest records" queryKey={["harvests", cid]} listUrl="/harvests" listParams={{ crop_cycle_id: cid }}
        createUrl="/harvests" itemUrl={(i) => `/harvests/${i}`} fixed={{ crop_cycle_id: cid }} readOnly={readOnly} invalidate={inv}
        emptyText={c.status === "planned" ? "Record the sowing date before recording a harvest." : "No harvest recorded yet."} addLabel="Record harvest"
        fields={[
          { name: "harvested_on", label: "Harvest date", type: "date", required: true, defaultValue: todayISO() },
          { name: "quantity", label: "Actual quantity", type: "number", required: true, min: 0.001 },
          { name: "unit", label: "Unit", type: "select", required: true, options: MASS_UNITS, defaultValue: "quintal" },
          { name: "quality_grade", label: "Quality grade" },
          { name: "moisture_pct", label: "Moisture % (if measured)", type: "number", min: 0, max: 100 },
          { name: "labour_cost", label: "Harvest labour cost (Rs)", type: "number", min: 0 },
          { name: "machinery_cost", label: "Harvest machinery cost (Rs)", type: "number", min: 0 },
          { name: "notes", label: "Notes", type: "textarea" },
        ]}
        columns={[
          { label: "Date", render: (r) => date(r.harvested_on) },
          { label: "Quantity", render: (r) => qty(r.quantity, r.unit) },
          { label: "Grade", render: (r) => r.quality_grade ?? "—" },
          { label: "Moisture", render: (r) => (r.moisture_pct !== null ? `${r.moisture_pct}%` : "Not measured") },
          { label: "Labour", render: (r) => money(r.labour_cost) },
          { label: "Machinery", render: (r) => money(r.machinery_cost) },
        ]}
      />
      {!readOnly && <Link to={`/farmer/mandi?cycle=${cid}`}><Button variant="earth">Sell available produce on Digital Mandi</Button></Link>}
    </div>
  );
}

function EconomicsTab({ c }: { c: CropCycle }) {
  const qc = useQueryClient();
  const [unit, setUnit] = useState("quintal");
  const [closing, setClosing] = useState(false);
  const [notes, setNotes] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const e = useQuery({ queryKey: ["economics", c.id, unit], queryFn: async () => (await api.get(`/crop-cycles/${c.id}/economics`, { params: { unit } })).data });
  const close = useMutation({
    mutationFn: async () => api.post(`/crop-cycles/${c.id}/close`, { closure_notes: notes || undefined }),
    onSuccess: () => {
      setClosing(false);
      qc.invalidateQueries({ queryKey: ["crop-cycle", c.id] });
      qc.invalidateQueries({ queryKey: ["crop-cycles"] });
      qc.invalidateQueries({ queryKey: ["economics", c.id] });
    },
    onError: (x) => setErr(errorMessage(x)),
  });
  const d = e.data;
  const chart = d ? Object.entries(d.actual.cost_by_category as Record<string, number>).map(([k, v]) => ({ name: label(k), amount: v })) : [];
  return (
    <QueryState isLoading={e.isLoading} error={e.error}>
      {d && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            Report unit:
            {["kg", "quintal", "tonne"].map((u) => (
              <Button key={u} size="sm" variant={u === unit ? "primary" : "secondary"} onClick={() => setUnit(u)}>{u}</Button>
            ))}
          </div>
          {d.missing.map((m: string) => <Alert key={m} tone="info">{m}</Alert>)}
          <div>
            <h3 className="mb-2 text-sm font-semibold text-forest-900">Actual (from your records)</h3>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Total cost" value={money(d.actual.total_cost)} />
              <Stat label="Gross revenue" value={money(d.actual.gross_revenue)} />
              <Stat label="Net profit / loss" value={money(d.actual.net_profit)} />
              <Stat label="Profit per acre" value={money(d.actual.profit_per_acre)} />
              <Stat label={`Break-even price per ${unit}`} value={money(d.actual.break_even_price)} />
              <Stat label={`Avg selling price per ${unit}`} value={money(d.actual.average_selling_price)} />
              <Stat label="Harvested" value={qty(d.actual.harvested_quantity, unit)} />
              <Stat label="Sold" value={qty(d.actual.sold_quantity, unit)} />
            </div>
          </div>
          <div>
            <h3 className="mb-2 text-sm font-semibold text-forest-900">Estimates (not actual records)</h3>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Planned cost" value={money(d.estimated.planned_cost)} />
              <Stat label="Estimated yield" value={qty(d.estimated.estimated_yield, unit)} />
              <Stat label="Expected revenue" value={money(d.estimated.expected_revenue)} />
              <Stat label="Expected profit" value={money(d.estimated.expected_profit)} />
            </div>
            <p className="mt-2 text-xs text-earth-600">
              Variance — cost: {money(d.comparison.cost_variance)} · yield: {qty(d.comparison.yield_variance, unit)} · revenue: {money(d.comparison.revenue_variance)}
            </p>
          </div>
          <Card title="Actual cost by category">
            {chart.length ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chart}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#efe5cc" />
                    <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 12 }} />
                    <Tooltip formatter={(v) => money(Number(v))} />
                    <Bar dataKey="amount" fill="#2c6b3a" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-sm text-earth-600">No actual expenses recorded yet.</p>
            )}
          </Card>
          {c.status !== "closed" && (
            <Card title="Close crop cycle">
              <p className="text-sm text-earth-700">Closing calculates the final profitability report, keeps every record for history and makes this cycle read-only. Start the next crop as a new cycle.</p>
              <Button className="mt-3" variant="earth" onClick={() => setClosing(true)}>Close this crop cycle</Button>
            </Card>
          )}
          <Modal open={closing} onClose={() => setClosing(false)} title="Close crop cycle">
            {err && <Alert tone="error">{err}</Alert>}
            <Field label="Closure notes"><Textarea value={notes} onChange={(x) => setNotes(x.target.value)} /></Field>
            <div className="mt-4 flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setClosing(false)}>Cancel</Button>
              <Button variant="earth" loading={close.isPending} onClick={() => { setErr(null); close.mutate(); }}>Confirm closure</Button>
            </div>
          </Modal>
        </div>
      )}
    </QueryState>
  );
}
