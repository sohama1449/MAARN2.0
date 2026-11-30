import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Droplets, LocateFixed, MapPinned, Plus } from "lucide-react";
import { api } from "../../lib/api";
import { useAuth } from "../../auth/AuthContext";
import { useI18n } from "../../lib/i18n";
import { useFarms } from "../../lib/hooks";
import { clean, num } from "../../lib/format";
import { DynamicForm } from "../../components/RecordManager";
import { Alert, Badge, Button, Card, EmptyState, Modal, PageHeader, QueryState } from "../../components/ui";
import { FARM_FIELDS } from "./farmForm";

export function useGeolocation() {
  const [coords, setCoords] = useState<{ latitude: number; longitude: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const locate = () => {
    setError(null);
    if (!navigator.geolocation) return setError("Location is not supported by this browser.");
    navigator.geolocation.getCurrentPosition(
      (p) => setCoords({ latitude: Number(p.coords.latitude.toFixed(6)), longitude: Number(p.coords.longitude.toFixed(6)) }),
      (e) => setError(e.message || "Could not get your location."),
      { enableHighAccuracy: true, timeout: 15000 },
    );
  };
  return { coords, error, locate };
}

export default function Farms() {
  const farms = useFarms();
  const qc = useQueryClient();
  const { user } = useAuth();
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const [open, setOpen] = useState(false);
  const geo = useGeolocation();
  const [formKey, setFormKey] = useState(0);

  useEffect(() => {
    if (params.get("new")) {
      setOpen(true);
      params.delete("new");
      setParams(params, { replace: true });
    }
  }, [params, setParams]);
  useEffect(() => setFormKey((k) => k + 1), [geo.coords]);

  const fp = user?.farmer_profile;
  const defaults = {
    name: fp?.initial_farm_name ?? "",
    area: fp?.initial_farm_area ?? "",
    area_unit: fp?.initial_farm_area_unit ?? "acre",
    state: fp?.state ?? "",
    district: fp?.district ?? "",
    village: fp?.village ?? "",
    latitude: geo.coords?.latitude ?? "",
    longitude: geo.coords?.longitude ?? "",
  };

  return (
    <>
      <PageHeader title={t("farms")} subtitle="Register every plot you manage. Records are private to your account."
        actions={<Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" /> {t("addFarm")}</Button>} />
      <QueryState isLoading={farms.isLoading} error={farms.error} onRetry={() => farms.refetch()}>
        {!farms.data?.length ? (
          <EmptyState icon={<MapPinned className="h-10 w-10" />} title={t("noFarm")} action={<Button onClick={() => setOpen(true)}>{t("addFarm")}</Button>} />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {farms.data.map((f) => (
              <Link key={f.id} to={`/farmer/farms/${f.id}`} className="block">
                <Card className="h-full transition hover:border-forest-200 hover:shadow">
                  <div className="flex items-start justify-between">
                    <div>
                      <h3 className="font-semibold text-forest-900">{f.name}</h3>
                      <p className="text-sm text-earth-600">{f.village}, {f.district}, {f.state}</p>
                    </div>
                    <Badge tone="green">{num(f.area)} {f.area_unit}</Badge>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2 text-xs">
                    {f.soil_type && <Badge>{f.soil_type} soil</Badge>}
                    {f.irrigation_available && <Badge tone="blue"><Droplets className="mr-1 h-3 w-3" />Irrigated</Badge>}
                    {f.latitude === null && <Badge tone="amber">No coordinates</Badge>}
                    <Badge>{f.active_crop_cycles} open crop cycles</Badge>
                  </div>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </QueryState>
      <Modal open={open} onClose={() => setOpen(false)} title="Add a farm" wide>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <Button type="button" variant="secondary" size="sm" onClick={geo.locate}><LocateFixed className="h-4 w-4" /> Use my location</Button>
          {geo.coords && <span className="text-xs text-earth-600">Location captured: {geo.coords.latitude}, {geo.coords.longitude}</span>}
          {geo.error && <Alert tone="warning">{geo.error}</Alert>}
        </div>
        <DynamicForm
          key={formKey}
          fields={FARM_FIELDS}
          defaults={defaults}
          onCancel={() => setOpen(false)}
          submitLabel="Create farm"
          onSubmit={async (v) => {
            await api.post("/farms", clean(v));
            setOpen(false);
            qc.invalidateQueries({ queryKey: ["farms"] });
            qc.invalidateQueries({ queryKey: ["dashboard"] });
          }}
        />
      </Modal>
    </>
  );
}
