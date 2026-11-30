import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { Alert, Card, PageHeader, QueryState, Stat, StatusBadge } from "../../components/ui";

export default function AdminDashboard() {
  const q = useQuery({ queryKey: ["admin-dashboard"], queryFn: async () => (await api.get("/admin/dashboard")).data });
  const d = q.data;
  return (
    <>
      <PageHeader title="Platform overview" />
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {d && (
          <div className="space-y-6">
            {d.pending_verifications > 0 && <Alert tone="warning">{d.pending_verifications} buyer verification request(s) await review. <Link to="/admin/verifications" className="underline">Review now</Link></Alert>}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Farmers" value={d.users.farmers} />
              <Stat label="Buyers" value={d.users.buyers} />
              <Stat label="Active listings" value={d.active_listings} />
              <Stat label="Knowledge documents" value={d.knowledge_documents} hint={`${d.reference_crops} reference crops`} />
            </div>
            <Card title="Orders by status">
              {!Object.keys(d.orders_by_status).length ? <p className="text-sm text-earth-600">No orders on the platform yet.</p> : (
                <ul className="grid gap-2 text-sm sm:grid-cols-3">{Object.entries(d.orders_by_status).map(([s, n]) => <li key={s} className="flex items-center justify-between rounded-lg bg-cream-50 px-3 py-2"><StatusBadge status={s} /><span className="font-medium">{String(n)}</span></li>)}</ul>
              )}
            </Card>
          </div>
        )}
      </QueryState>
    </>
  );
}
