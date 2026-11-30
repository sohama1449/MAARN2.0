import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Sprout } from "lucide-react";
import { api } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { AREA_UNITS, MASS_UNITS, SEASONS, useCycles, useFarms } from "../../lib/hooks";
import { clean, date, label, num } from "../../lib/format";
import { DynamicForm, type FieldDef } from "../../components/RecordManager";
import { Button, Card, EmptyState, Modal, PageHeader, QueryState, Select, StatusBadge, Table, Td } from "../../components/ui";

export default function CropCycles() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [status, setStatus] = useState("");
  const cycles = useCycles(status ? { status } : undefined);
  const farms = useFarms();
  const crops = useQuery({ queryKey: ["crop-reference"], queryFn: async () => (await api.get("/crops")).data as any[] });
  const [open, setOpen] = useState(false);
  const [presetFarm, setPresetFarm] = useState<string>("");

  useEffect(() => {
    if (params.get("new")) {
      setPresetFarm(params.get("farm") ?? "");
      setOpen(true);
      setParams({}, { replace: true });
    }
  }, [params, setParams]);

  const fields: FieldDef[] = useMemo(
    () => [
      { name: "farm_id", label: "Farm", type: "select", required: true, options: (farms.data || []).map((f) => ({ value: f.id, label: f.name })) },
      {
        name: "crop_id", label: "Reference crop (optional)", type: "select",
        options: (crops.data || []).map((c) => ({ value: c.id, label: c.name })),
        hint: crops.data?.length ? "Selecting a reference crop pre-fills its growth stages and requirements." : "No verified reference crops installed yet; enter the crop name below.",
      },
      { name: "crop_name", label: "Crop name", required: true },
      { name: "variety_name", label: "Variety" },
      { name: "season", label: "Season", type: "select", options: SEASONS },
      { name: "season_year", label: "Season year", type: "number", min: 2000, max: 2100 },
      { name: "area", label: "Planned area", type: "number", required: true, min: 0.0001 },
      { name: "area_unit", label: "Area unit", type: "select", required: true, options: AREA_UNITS, defaultValue: "acre" },
      { name: "planned_sowing_date", label: "Expected sowing date", type: "date" },
      { name: "expected_harvest_date", label: "Expected harvest date", type: "date" },
      { name: "growth_stages", label: "Growth stages (comma-separated)", hint: "Stages differ by crop; leave blank to use the reference crop's stages." },
      { name: "estimated_yield", label: "Estimated yield (your estimate)", type: "number", min: 0 },
      { name: "estimated_yield_unit", label: "Yield unit", type: "select", options: MASS_UNITS },
      { name: "expected_price_per_unit", label: "Expected price (your estimate, Rs)", type: "number", min: 0 },
      { name: "expected_price_unit", label: "Price per", type: "select", options: MASS_UNITS },
      { name: "notes", label: "Notes", type: "textarea" },
    ],
    [farms.data, crops.data],
  );

  return (
    <>
      <PageHeader title={t("crops")} subtitle="Each crop cycle runs from planning to sale and closure, with its own records and economics."
        actions={<Button onClick={() => setOpen(true)} disabled={!farms.data?.length}><Plus className="h-4 w-4" /> New crop cycle</Button>} />
      <div className="mb-4 max-w-xs">
        <Select value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All statuses"
          options={["planned", "active", "harvested", "closed", "abandoned"].map((s) => ({ value: s, label: label(s) }))} />
      </div>
      {!farms.isLoading && !farms.data?.length ? (
        <EmptyState icon={<Sprout className="h-10 w-10" />} title={t("noFarm")} action={<Link to="/farmer/farms?new=1"><Button>{t("addFarm")}</Button></Link>} />
      ) : (
        <Card>
          <QueryState isLoading={cycles.isLoading} error={cycles.error} onRetry={() => cycles.refetch()}>
            {!cycles.data?.length ? (
              <EmptyState title={t("noCrop")} action={<Button onClick={() => setOpen(true)}>Start a crop cycle</Button>} />
            ) : (
              <Table head={["Crop", "Farm", "Season", "Area", "Stage", "Sown", "Expected harvest", "Status"]}>
                {cycles.data.map((c) => (
                  <tr key={c.id}>
                    <Td><Link className="font-medium text-forest-700 hover:underline" to={`/farmer/crops/${c.id}`}>{c.crop_name}{c.variety_name ? ` · ${c.variety_name}` : ""}</Link></Td>
                    <Td>{c.farm_name}</Td>
                    <Td>{label(c.season)} {c.season_year ?? ""}</Td>
                    <Td>{num(c.area)} {c.area_unit}</Td>
                    <Td>{c.current_stage ?? "—"}</Td>
                    <Td>{date(c.sowing_date)}</Td>
                    <Td>{date(c.expected_harvest_date)}</Td>
                    <Td><StatusBadge status={c.status} /></Td>
                  </tr>
                ))}
              </Table>
            )}
          </QueryState>
        </Card>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="New crop cycle" wide>
        <DynamicForm
          fields={fields}
          defaults={{ farm_id: presetFarm, season_year: new Date().getFullYear() }}
          onCancel={() => setOpen(false)}
          submitLabel="Create crop cycle"
          onSubmit={async (v) => {
            const body: Record<string, any> = clean(v);
            body.growth_stages = (v.growth_stages || "").split(",").map((s: string) => s.trim()).filter(Boolean);
            if (body.crop_id && !body.crop_name) body.crop_name = crops.data?.find((c) => String(c.id) === String(body.crop_id))?.name;
            await api.post("/crop-cycles", body);
            setOpen(false);
            qc.invalidateQueries({ queryKey: ["crop-cycles"] });
            qc.invalidateQueries({ queryKey: ["dashboard"] });
          }}
        />
        <p className="mt-3 text-xs text-earth-500">Estimates are labelled as estimates everywhere and never mixed with actual records.</p>
      </Modal>
    </>
  );
}
