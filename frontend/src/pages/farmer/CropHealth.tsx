import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Camera, ShieldAlert } from "lucide-react";
import { api, errorMessage } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { OPEN_CYCLE_STATUSES, useCycles } from "../../lib/hooks";
import { label } from "../../lib/format";
import { Alert, Badge, Button, Card, EmptyState, Field, PageHeader, Select, StatusBadge, Textarea } from "../../components/ui";

export default function CropHealth() {
  const { t, lang } = useI18n();
  const cycles = useCycles({ status: OPEN_CYCLE_STATUSES });
  const [cycleId, setCycleId] = useState("");
  const [symptoms, setSymptoms] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const run = useMutation({
    mutationFn: async () => {
      const fd = new FormData();
      fd.append("crop_cycle_id", cycleId);
      fd.append("language", lang);
      if (symptoms.trim()) fd.append("symptoms", symptoms.trim());
      if (file) fd.append("image", file);
      return (await api.post("/crop-health/analyse", fd)).data;
    },
  });
  const r = run.data;
  const s = r?.screening;

  return (
    <>
      <PageHeader title={t("cropHealth")} subtitle="AI-assisted screening of possible causes. It is not a diagnosis — confirm with your KVK or plant-protection officer." />
      {!cycles.isLoading && !cycles.data?.length ? (
        <EmptyState title={t("noCrop")} action={<Link to="/farmer/crops?new=1"><Button>Start a crop cycle</Button></Link>} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-5">
          <Card title="Describe the problem" className="lg:col-span-2">
            <div className="space-y-4">
              <Field label="Crop cycle" required>
                <Select value={cycleId} onChange={(e) => setCycleId(e.target.value)} placeholder="Select…" options={(cycles.data || []).map((c) => ({ value: c.id, label: `${c.crop_name} (${c.farm_name})` }))} />
              </Field>
              <Field label="Photo of the affected plant part" hint="Daylight, close-up, in focus. JPEG/PNG/WEBP.">
                <input type="file" accept="image/jpeg,image/png,image/webp" className="block w-full text-sm" onChange={(e) => {
                  const f = e.target.files?.[0] ?? null;
                  setFile(f);
                  setPreview(f ? URL.createObjectURL(f) : null);
                }} />
              </Field>
              {preview && <img src={preview} alt="Selected crop" className="max-h-56 rounded-xl object-cover" />}
              <Field label="Symptoms you observe" hint="e.g. yellow spots with brown margins on older leaves, spreading in patches">
                <Textarea value={symptoms} onChange={(e) => setSymptoms(e.target.value)} />
              </Field>
              {run.error && <Alert tone="error">{errorMessage(run.error)}</Alert>}
              <Button className="w-full" disabled={!cycleId || (!file && !symptoms.trim())} loading={run.isPending} onClick={() => run.mutate()}>
                <Camera className="h-4 w-4" /> Screen crop health
              </Button>
            </div>
          </Card>
          <div className="space-y-4 lg:col-span-3">
            {!r && <EmptyState icon={<ShieldAlert className="h-10 w-10" />} title="Results will appear here">Upload a photo and/or describe symptoms.</EmptyState>}
            {r?.image && (
              <Card title="Photo quality check">
                <p className="text-sm">Sharpness {r.image.quality.sharpness_score} · brightness {r.image.quality.mean_brightness} · {r.image.quality.width}×{r.image.quality.height}px</p>
                {r.image.quality.issues.map((i: string) => <p key={i} className="text-sm text-amber-800">• {i}</p>)}
                <p className="mt-1 text-xs text-earth-600">{r.image.quality.note}</p>
              </Card>
            )}
            {s && s.status !== "ok" && <Alert tone="warning" title="AI screening unavailable">{s.message}</Alert>}
            {s?.status === "ok" && (
              <Card title={<span>Screening result <StatusBadge status={`${s.uncertainty}`} /> uncertainty</span>}>
                <div className="space-y-4 text-sm">
                  {!!s.observed_symptoms?.length && (
                    <div><h3 className="font-medium">Observed symptoms</h3><ul className="list-disc pl-5">{s.observed_symptoms.map((x: string) => <li key={x}>{x}</li>)}</ul></div>
                  )}
                  <div>
                    <h3 className="font-medium">Possible causes</h3>
                    <ul className="mt-1 space-y-2">
                      {(s.possible_causes || []).map((p: any) => (
                        <li key={p.name} className="rounded-lg bg-cream-50 p-2">
                          <span className="font-medium">{p.name}</span> <Badge tone={p.likelihood === "high" ? "red" : p.likelihood === "medium" ? "amber" : "gray"}>{label(p.likelihood)} likelihood</Badge>
                          <p className="text-earth-700">{p.reasoning}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                  {!!s.image_limitations?.length && <p className="text-xs text-earth-600">Image limitations: {s.image_limitations.join("; ")}</p>}
                  <div><h3 className="font-medium">Suggested next steps</h3><ul className="list-disc pl-5">{(s.suggested_next_steps || []).map((x: string) => <li key={x}>{x}</li>)}</ul></div>
                  <Alert tone="info" title="Expert consultation">{s.expert_consultation}</Alert>
                  <p className="text-xs text-earth-500">Method: {label(s.method)} · model {s.model}</p>
                </div>
              </Card>
            )}
            {r && (
              <>
                {!!r.reference_sources?.length && (
                  <Card title="Knowledge sources consulted">
                    <ul className="text-sm">{r.reference_sources.map((d: any) => <li key={d.id + "-" + d.page}>{d.title} — {d.publisher}{d.page ? `, p.${d.page}` : ""}</li>)}</ul>
                  </Card>
                )}
                <Alert tone="info">{r.disclaimer} Record what you observe as a crop observation to track follow-ups.</Alert>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
