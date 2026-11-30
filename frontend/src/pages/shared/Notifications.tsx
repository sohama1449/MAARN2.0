import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { api } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import type { Notification } from "../../lib/types";
import { dateTime, label } from "../../lib/format";
import { Badge, Button, Card, EmptyState, PageHeader, QueryState, cx } from "../../components/ui";

export default function Notifications() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["notifications", "all"], queryFn: async () => (await api.get<Notification[]>("/notifications")).data });
  const refresh = () => qc.invalidateQueries({ queryKey: ["notifications"] });
  const read = useMutation({ mutationFn: async (id: number) => api.post(`/notifications/${id}/read`), onSuccess: refresh });
  const readAll = useMutation({ mutationFn: async () => api.post("/notifications/read-all"), onSuccess: refresh });
  return (
    <>
      <PageHeader title={t("notifications")} actions={<Button variant="secondary" onClick={() => readAll.mutate()} loading={readAll.isPending}>Mark all as read</Button>} />
      <Card>
        <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
          {!q.data?.length ? <EmptyState icon={<Bell className="h-8 w-8" />} title="No notifications yet." >Notifications appear for real events: reminders you scheduled, enquiries, offers, orders and verification updates.</EmptyState> : (
            <ul className="divide-y divide-cream-100">
              {q.data.map((n) => (
                <li key={n.id} className={cx("flex items-start justify-between gap-3 py-3", !n.read_at && "font-medium")}>
                  <button className="text-left" onClick={() => { if (!n.read_at) read.mutate(n.id); if (n.link) nav(n.link); }}>
                    <p className="text-sm text-forest-900">{!n.read_at && <span className="mr-2 inline-block h-2 w-2 rounded-full bg-leaf-500" />}{n.title}</p>
                    <p className="text-sm font-normal text-earth-700">{n.body}</p>
                    <p className="text-xs font-normal text-earth-500">{dateTime(n.created_at)}</p>
                  </button>
                  <Badge>{label(n.category)}</Badge>
                </li>
              ))}
            </ul>
          )}
        </QueryState>
      </Card>
    </>
  );
}
