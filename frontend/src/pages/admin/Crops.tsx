import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { api } from "../../lib/api";
import { clean } from "../../lib/format";
import { DynamicForm, type FieldDef } from "../../components/RecordManager";
import { Alert, Badge, Button, Card, EmptyState, Modal, PageHeader, QueryState, Table, Td } from "../../components/ui";

const LIST_FIELDS = ["seasons", "growth_stages", "suitable_soils"];
const FIELDS: FieldDef[] = [
  { name: "name", label: "Crop name", required: true },
  { name: "scientific_name", label: "Scientific name" },
  { name: "category", label: "Category", hint: "cereal, pulse, oilseed, vegetable…" },
  { name: "seasons", label: "Seasons (comma-separated)" },
  { name: "growth_stages", label: "Growth stages in order (comma-separated)" },
  { name: "duration_days_min", label: "Duration min (days)", type: "number", min: 1 },
  { name: "duration_days_max", label: "Duration max (days)", type: "number", min: 1 },
  { name: "ph_min", label: "pH min", type: "number", min: 0, max: 14 },
  { name: "ph_max", label: "pH max", type: "number", min: 0, max: 14 },
  { name: "temp_min_c", label: "Temperature min (°C)", type: "number" },
  { name: "temp_max_c", label: "Temperature max (°C)", type: "number" },
  { name: "rainfall_min_mm", label: "Rainfall min (mm)", type: "number", min: 0 },
  { name: "rainfall_max_mm", label: "Rainfall max (mm)", type: "number", min: 0 },
  { name: "suitable_soils", label: "Suitable soils (comma-separated)" },
  { name: "source_title", label: "Source title", required: true, hint: "Required: the document the values come from" },
  { name: "source_publisher", label: "Source publisher", hint: "e.g. ICAR-IARI, state agricultural university" },
  { name: "source_url", label: "Source URL" },
  { name: "notes", label: "Notes", type: "textarea" },
];

function toBody(v: Record<string, any>) {
  const b: Record<string, any> = clean(v);
  for (const f of LIST_FIELDS) b[f] = (v[f] || "").split(",").map((s: string) => s.trim()).filter(Boolean);
  return b;
}

export default function AdminCrops() {
  const qc = useQueryClient();
  const [editing, setEditing] = useState<any | null>(null);
  const [creating, setCreating] = useState(false);
  const q = useQuery({ queryKey: ["admin-crops"], queryFn: async () => (await api.get("/admin/crops")).data as any[] });
  const toggle = useMutation({ mutationFn: async (id: number) => api.post(`/admin/crops/${id}/toggle`), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-crops"] }) });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["admin-crops"] });
    qc.invalidateQueries({ queryKey: ["crop-reference"] });
  };
  return (
    <>
      <PageHeader title="Reference crops" subtitle="Verified crop requirements used by crop planning. Every entry must cite its source; nothing is pre-installed."
        actions={<Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> Add crop</Button>} />
      <Alert tone="info">Bulk import is available from the server: <code>python -m app.cli import-crops crops.json</code></Alert>
      <Card className="mt-4">
        <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
          {!q.data?.length ? <EmptyState title="No reference crops installed." /> : (
            <Table head={["Crop", "pH", "Temp °C", "Duration", "Stages", "Source", "Active", ""]}>
              {q.data.map((c) => (
                <tr key={c.id}>
                  <Td>{c.name}</Td>
                  <Td>{c.ph_min ?? "?"}–{c.ph_max ?? "?"}</Td>
                  <Td>{c.temp_min_c ?? "?"}–{c.temp_max_c ?? "?"}</Td>
                  <Td>{c.duration_days_min ?? "?"}–{c.duration_days_max ?? "?"} d</Td>
                  <Td>{c.growth_stages.length}</Td>
                  <Td className="max-w-xs truncate">{c.source_url ? <a href={c.source_url} target="_blank" rel="noreferrer" className="text-forest-700 hover:underline">{c.source_title}</a> : c.source_title}</Td>
                  <Td>{c.is_active ? <Badge tone="green">Active</Badge> : <Badge>Inactive</Badge>}</Td>
                  <Td className="space-x-1">
                    <Button size="sm" variant="secondary" onClick={() => setEditing(c)}>Edit</Button>
                    <Button size="sm" variant="ghost" onClick={() => toggle.mutate(c.id)}>{c.is_active ? "Deactivate" : "Activate"}</Button>
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </QueryState>
      </Card>
      <Modal open={creating} onClose={() => setCreating(false)} title="Add reference crop" wide>
        <DynamicForm fields={FIELDS} onCancel={() => setCreating(false)} onSubmit={async (v) => { await api.post("/admin/crops", toBody(v)); setCreating(false); refresh(); }} />
      </Modal>
      <Modal open={!!editing} onClose={() => setEditing(null)} title="Edit reference crop" wide>
        {editing && (
          <DynamicForm fields={FIELDS} defaults={{ ...editing, ...Object.fromEntries(LIST_FIELDS.map((f) => [f, (editing[f] || []).join(", ")])) }}
            onCancel={() => setEditing(null)} onSubmit={async (v) => { await api.put(`/admin/crops/${editing.id}`, toBody(v)); setEditing(null); refresh(); }} />
        )}
      </Modal>
    </>
  );
}
