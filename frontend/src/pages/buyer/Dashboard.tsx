import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Search, ShieldCheck } from "lucide-react";
import { api } from "../../lib/api";
import { label, money } from "../../lib/format";
import { Alert, Button, Card, PageHeader, QueryState, Stat, StatusBadge } from "../../components/ui";

export default function BuyerDashboard() {
  const q = useQuery({ queryKey: ["dashboard", "buyer"], queryFn: async () => (await api.get("/dashboard/buyer")).data });
  const d = q.data;
  const verified = d?.verification_status === "approved";
  return (
    <>
      <PageHeader title={d?.business_name ?? "Buyer dashboard"} actions={<Link to="/buyer/marketplace"><Button><Search className="h-4 w-4" /> Discover produce</Button></Link>} />
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {d && (
          <div className="space-y-6">
            {!verified && (
              <Alert tone="warning" title={<>Business verification: {label(d.verification_status)}</>}>
                Until AgriMind verifies your business you can browse and save listings, but cannot send enquiries, make offers or place orders.{" "}
                <Link to="/buyer/verification" className="font-medium underline">{d.verification_status === "not_submitted" ? "Submit verification" : "View verification status"}</Link>
              </Alert>
            )}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Verification" value={<StatusBadge status={d.verification_status} />} />
              <Stat label="Saved listings" value={d.saved_listings} />
              <Stat label="Open enquiries" value={d.open_enquiries} />
              <Stat label="Completed purchases" value={money(d.completed_purchase_value)} hint="Sum of completed order totals" />
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Orders by status" actions={<Link to="/buyer/orders" className="text-sm text-forest-700 hover:underline">All orders</Link>}>
                {!Object.keys(d.orders_by_status).length ? <p className="text-sm text-earth-600">No orders yet.</p> : (
                  <ul className="space-y-2 text-sm">{Object.entries(d.orders_by_status).map(([s, n]) => <li key={s} className="flex justify-between"><StatusBadge status={s} /><span>{String(n)}</span></li>)}</ul>
                )}
              </Card>
              <Card title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4" />Preferred commodities</span>}>
                <p className="text-sm">{d.preferred_commodities.length ? d.preferred_commodities.join(", ") : "None set"}</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {d.preferred_commodities.map((c: string) => <Link key={c} to={`/buyer/marketplace?commodity=${encodeURIComponent(c)}`}><Button size="sm" variant="secondary">Find {c}</Button></Link>)}
                </div>
              </Card>
            </div>
          </div>
        )}
      </QueryState>
    </>
  );
}
