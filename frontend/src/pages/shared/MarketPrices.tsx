import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Search } from "lucide-react";
import { api } from "../../lib/api";
import { date, dateTime, money } from "../../lib/format";
import { Alert, Badge, Button, Card, EmptyState, Field, Input, PageHeader, QueryState, Table, Td } from "../../components/ui";

export default function MarketPrices() {
  const [form, setForm] = useState({ commodity: "", state: "", district: "" });
  const [query, setQuery] = useState<typeof form | null>(null);
  const q = useQuery({
    queryKey: ["market-prices", query],
    queryFn: async () => (await api.get("/market/prices", { params: { commodity: query!.commodity, state: query!.state || undefined, district: query!.district || undefined } })).data,
    enabled: !!query,
  });
  const d = q.data;
  const byDate: Record<string, number[]> = {};
  for (const r of d?.records || []) if (r.modal_price !== null) (byDate[r.arrival_date] ||= []).push(r.modal_price);
  const chart = Object.entries(byDate).sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => ({ date: k.slice(5), avg: Math.round(v.reduce((s, x) => s + x, 0) / v.length) }));

  return (
    <>
      <PageHeader title="Market prices" subtitle="Official wholesale mandi prices from AGMARKNET via data.gov.in. Shown only when the official source returns records." />
      <Card className="mb-6">
        <form className="grid gap-3 md:grid-cols-4" onSubmit={(e) => { e.preventDefault(); if (form.commodity.trim().length >= 2) setQuery({ ...form }); }}>
          <Field label="Commodity" required><Input value={form.commodity} onChange={(e) => setForm({ ...form, commodity: e.target.value })} placeholder="e.g. Onion" /></Field>
          <Field label="State"><Input value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })} placeholder="e.g. Maharashtra" /></Field>
          <Field label="District"><Input value={form.district} onChange={(e) => setForm({ ...form, district: e.target.value })} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={form.commodity.trim().length < 2}><Search className="h-4 w-4" /> Get prices</Button></div>
        </form>
      </Card>
      {!query ? <EmptyState title="Search a commodity to see official prices." /> : (
        <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
          {d && (
            <div className="space-y-4">
              {d.status === "not_configured" && <Alert tone="warning" title="Market information unavailable">{d.reason}</Alert>}
              {d.status === "unavailable" && <Alert tone="warning" title="Official source unavailable" onRetry={() => q.refetch()}>{d.reason}</Alert>}
              {d.status === "historical" && <Alert tone="warning" title="Showing previously retrieved prices">{d.reason} The records below are historical; check their dates.</Alert>}
              {d.status !== "not_configured" && !d.records.length && <Alert tone="info">No official price records were returned for this search.</Alert>}
              {!!d.records.length && (
                <>
                  <p className="text-xs text-earth-600">Source: {d.source}{d.retrieved_at ? ` · retrieved ${dateTime(d.retrieved_at)}` : ""} · {d.note}</p>
                  {chart.length > 1 && (
                    <Card title="Average modal price by arrival date (INR/quintal)">
                      <div className="h-64">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={chart}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#efe5cc" />
                            <XAxis dataKey="date" tick={{ fontSize: 12 }} />
                            <YAxis tick={{ fontSize: 12 }} />
                            <Tooltip formatter={(v) => money(Number(v))} />
                            <Line type="monotone" dataKey="avg" stroke="#2c6b3a" strokeWidth={2} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </Card>
                  )}
                  <Card>
                    <Table head={["Arrival date", "Market", "District", "Variety", "Min", "Max", "Modal", "Freshness"]}>
                      {d.records.map((r: any, i: number) => (
                        <tr key={i}>
                          <Td>{date(r.arrival_date)}</Td>
                          <Td>{r.market}</Td>
                          <Td>{r.district ?? "—"}</Td>
                          <Td>{r.variety ?? "—"}</Td>
                          <Td>{money(r.min_price)}</Td>
                          <Td>{money(r.max_price)}</Td>
                          <Td className="font-medium">{money(r.modal_price)}</Td>
                          <Td>{r.age_days <= 2 ? <Badge tone="green">{r.age_days} d old</Badge> : <Badge tone="amber">{r.age_days} d old</Badge>}</Td>
                        </tr>
                      ))}
                    </Table>
                  </Card>
                </>
              )}
            </div>
          )}
        </QueryState>
      )}
    </>
  );
}
