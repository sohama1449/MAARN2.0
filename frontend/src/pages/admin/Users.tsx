import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, errorMessage } from "../../lib/api";
import { dateTime, label } from "../../lib/format";
import { Alert, Badge, Button, Card, Input, PageHeader, QueryState, Select, StatusBadge, Table, Td } from "../../components/ui";

export default function AdminUsers() {
  const qc = useQueryClient();
  const [role, setRole] = useState("");
  const [search, setSearch] = useState("");
  const [applied, setApplied] = useState("");
  const [page, setPage] = useState(1);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["admin-users", role, applied, page],
    queryFn: async () => (await api.get("/admin/users", { params: { role: role || undefined, q: applied || undefined, page } })).data,
  });
  const act = useMutation({
    mutationFn: async ({ id, action }: { id: number; action: "suspend" | "reactivate" }) =>
      api.post(`/admin/users/${id}/${action}`, action === "suspend" ? { reason: window.prompt("Reason for suspension") || undefined } : undefined),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-users"] }),
    onError: (e) => setErr(errorMessage(e)),
  });
  return (
    <>
      <PageHeader title="Users" />
      <Card>
        <form className="mb-4 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied(search); }}>
          <div className="w-40"><Select value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} placeholder="All roles" options={["farmer", "buyer", "admin"].map((r) => ({ value: r, label: label(r) }))} /></div>
          <div className="w-64"><Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name or email" /></div>
          <Button type="submit" variant="secondary">Search</Button>
        </form>
        {err && <div className="mb-3"><Alert tone="error">{err}</Alert></div>}
        <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
          {q.data && (
            <>
              <Table head={["Name", "Email", "Role", "Status", "Email verified", "Registered", "Last login", ""]}>
                {q.data.items.map((u: any) => (
                  <tr key={u.id}>
                    <Td>{u.full_name}</Td>
                    <Td>{u.email}</Td>
                    <Td><Badge>{label(u.role)}</Badge></Td>
                    <Td><StatusBadge status={u.status} /></Td>
                    <Td>{u.email_verified ? "Yes" : "No"}</Td>
                    <Td>{dateTime(u.created_at)}</Td>
                    <Td>{dateTime(u.last_login_at)}</Td>
                    <Td>
                      {u.role !== "admin" && u.status === "active" && <Button size="sm" variant="danger" onClick={() => act.mutate({ id: u.id, action: "suspend" })}>Suspend</Button>}
                      {u.status === "suspended" && <Button size="sm" variant="secondary" onClick={() => act.mutate({ id: u.id, action: "reactivate" })}>Reactivate</Button>}
                    </Td>
                  </tr>
                ))}
              </Table>
              <div className="mt-4 flex items-center gap-3 text-sm">
                <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
                <span>{q.data.total} users</span>
                <Button size="sm" variant="secondary" disabled={page * 25 >= q.data.total} onClick={() => setPage((p) => p + 1)}>Next</Button>
              </div>
            </>
          )}
        </QueryState>
      </Card>
    </>
  );
}
