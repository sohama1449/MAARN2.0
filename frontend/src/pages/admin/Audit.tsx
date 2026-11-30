import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { dateTime } from "../../lib/format";
import { Button, Card, Input, PageHeader, QueryState, Table, Td } from "../../components/ui";

export default function AdminAudit() {
  const [action, setAction] = useState("");
  const [applied, setApplied] = useState("");
  const q = useQuery({ queryKey: ["audit", applied], queryFn: async () => (await api.get("/admin/audit-logs", { params: { action: applied || undefined, limit: 300 } })).data as any[] });
  return (
    <>
      <PageHeader title="Audit logs" subtitle="Security-relevant platform activity: logins, registrations, verifications, listing and order changes." />
      <Card>
        <form className="mb-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); setApplied(action); }}>
          <div className="w-64"><Input value={action} onChange={(e) => setAction(e.target.value)} placeholder="Action prefix, e.g. auth. or order." /></div>
          <Button type="submit" variant="secondary">Filter</Button>
        </form>
        <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
          <Table head={["Time", "Actor", "Action", "Entity", "IP", "Details"]}>
            {(q.data || []).map((a) => (
              <tr key={a.id}>
                <Td>{dateTime(a.time)}</Td><Td>{a.actor_id ?? "system"}</Td><Td>{a.action}</Td>
                <Td>{a.entity_type ? `${a.entity_type} #${a.entity_id}` : "—"}</Td><Td>{a.ip_address ?? "—"}</Td>
                <Td className="max-w-md truncate text-xs">{Object.keys(a.details || {}).length ? JSON.stringify(a.details) : ""}</Td>
              </tr>
            ))}
          </Table>
        </QueryState>
      </Card>
    </>
  );
}
