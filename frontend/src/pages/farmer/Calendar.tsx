import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Check, Trash2 } from "lucide-react";
import { api, errorMessage } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { ACTIVITY_TYPES, OPEN_CYCLE_STATUSES, useCycles, useFarms } from "../../lib/hooks";
import { clean, date, label, todayISO } from "../../lib/format";
import { DynamicForm } from "../../components/RecordManager";
import { Alert, Badge, Button, Card, EmptyState, Modal, PageHeader, QueryState, Select, StatusBadge } from "../../components/ui";

export default function Calendar() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const farms = useFarms();
  const cycles = useCycles({ status: OPEN_CYCLE_STATUSES });
  const [status, setStatus] = useState("planned");
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const acts = useQuery({
    queryKey: ["activities", status],
    queryFn: async () => (await api.get("/activities", { params: status ? { status } : {} })).data as any[],
  });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["activities"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const patch = useMutation({
    mutationFn: async ({ id, body }: { id: number; body: any }) => api.patch(`/activities/${id}`, body),
    onSuccess: refresh,
    onError: (e) => setErr(errorMessage(e)),
  });
  const del = useMutation({ mutationFn: async (id: number) => api.delete(`/activities/${id}`), onSuccess: refresh, onError: (e) => setErr(errorMessage(e)) });

  const grouped = useMemo(() => {
    const g: Record<string, any[]> = {};
    for (const a of acts.data || []) (g[a.scheduled_date] ||= []).push(a);
    return Object.entries(g).sort(([a], [b]) => a.localeCompare(b));
  }, [acts.data]);
  const today = todayISO();
  const farmName = (id: number) => farms.data?.find((f) => f.id === id)?.name ?? "";
  const cycleName = (id: number | null) => (id ? cycles.data?.find((c) => c.id === id)?.crop_name ?? "" : "");

  return (
    <>
      <PageHeader title={t("calendar")} subtitle="Plan irrigation, fertilizer, inspections, spraying, harvest preparation and maintenance. Reminders come only from activities you create."
        actions={<Button onClick={() => setOpen(true)} disabled={!farms.data?.length}><CalendarPlus className="h-4 w-4" /> New activity</Button>} />
      <div className="mb-4 max-w-xs">
        <Select value={status} onChange={(e) => setStatus(e.target.value)} placeholder="All"
          options={["planned", "done", "skipped", "cancelled"].map((s) => ({ value: s, label: label(s) }))} />
      </div>
      {err && <div className="mb-4"><Alert tone="error">{err}</Alert></div>}
      <QueryState isLoading={acts.isLoading} error={acts.error} onRetry={() => acts.refetch()}>
        {!grouped.length ? (
          <EmptyState title="No activities to show." action={farms.data?.length ? <Button onClick={() => setOpen(true)}>Plan an activity</Button> : undefined}>
            {!farms.data?.length && t("noFarm")}
          </EmptyState>
        ) : (
          <div className="space-y-4">
            {grouped.map(([day, items]) => (
              <Card key={day} title={<span>{date(day)} {day < today && status === "planned" && <Badge tone="red">Overdue</Badge>} {day === today && <Badge tone="green">Today</Badge>}</span>}>
                <ul className="divide-y divide-cream-100">
                  {items.map((a) => (
                    <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 py-2">
                      <div>
                        <p className="font-medium text-forest-900">{a.title}</p>
                        <p className="text-xs text-earth-600">{label(a.activity_type)} · {farmName(a.farm_id)}{a.crop_cycle_id ? ` · ${cycleName(a.crop_cycle_id)}` : ""}{a.description ? ` · ${a.description}` : ""}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={a.status} />
                        {a.status === "planned" && (
                          <>
                            <Button size="sm" variant="secondary" onClick={() => patch.mutate({ id: a.id, body: { status: "done", completed_date: todayISO() } })}><Check className="h-4 w-4" /> Done</Button>
                            <Button size="sm" variant="ghost" onClick={() => patch.mutate({ id: a.id, body: { status: "skipped" } })}>Skip</Button>
                          </>
                        )}
                        <button aria-label="Delete" className="rounded p-1 text-red-700 hover:bg-red-50" onClick={() => window.confirm("Delete activity?") && del.mutate(a.id)}><Trash2 className="h-4 w-4" /></button>
                      </div>
                    </li>
                  ))}
                </ul>
              </Card>
            ))}
          </div>
        )}
      </QueryState>
      <Modal open={open} onClose={() => setOpen(false)} title="New farm activity" wide>
        <DynamicForm
          onCancel={() => setOpen(false)}
          fields={[
            { name: "farm_id", label: "Farm", type: "select", required: true, options: (farms.data || []).map((f) => ({ value: f.id, label: f.name })) },
            { name: "crop_cycle_id", label: "Crop cycle (optional)", type: "select", options: (cycles.data || []).map((c) => ({ value: c.id, label: `${c.crop_name} (${c.farm_name})` })) },
            { name: "activity_type", label: "Activity type", type: "select", required: true, options: ACTIVITY_TYPES },
            { name: "title", label: "Title", required: true },
            { name: "scheduled_date", label: "Scheduled date", type: "date", required: true, defaultValue: todayISO() },
            { name: "remind_days_before", label: "Remind days before", type: "number", min: 0, max: 30, defaultValue: 1 },
            { name: "labour_count", label: "Labour (people)", type: "number", min: 0 },
            { name: "machinery", label: "Machinery" },
            { name: "email_reminder", label: "Also send an email reminder", type: "checkbox" },
            { name: "description", label: "Description", type: "textarea" },
          ]}
          onSubmit={async (v) => {
            await api.post("/activities", clean(v));
            setOpen(false);
            refresh();
          }}
        />
      </Modal>
    </>
  );
}
