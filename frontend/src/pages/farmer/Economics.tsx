import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Download } from "lucide-react";
import { api, errorMessage } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { label, money } from "../../lib/format";
import { Alert, Button, Card, EmptyState, Field, Input, PageHeader, QueryState, Stat, StatusBadge, Table, Td } from "../../components/ui";

function downloadCsv(rows: Record<string, any>[], filename: string) {
  if (!rows.length) return;
  const headers = Object.keys(rows[0]);
  const esc = (v: any) => (v === null || v === undefined ? "" : `"${String(v).replace(/"/g, '""')}"`);
  const csv = [headers.join(","), ...rows.map((r) => headers.map((h) => esc(r[h])).join(","))].join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function Economics() {
  const { t } = useI18n();
  const s = useQuery({ queryKey: ["economics-summary"], queryFn: async () => (await api.get("/economics/summary")).data });
  const d = s.data;
  const [calc, setCalc] = useState({ expenses: "", sale_quantity: "", sale_price: "", area_acres: "" });
  const run = useMutation({
    mutationFn: async () =>
      (
        await api.post("/economics/calculate", {
          expenses: calc.expenses.split(/[,\s]+/).filter(Boolean).map(Number),
          sale_quantity: calc.sale_quantity ? Number(calc.sale_quantity) : undefined,
          sale_price: calc.sale_price ? Number(calc.sale_price) : undefined,
          area_acres: calc.area_acres ? Number(calc.area_acres) : undefined,
        })
      ).data,
  });

  return (
    <>
      <PageHeader title={t("economics")} subtitle="Every figure is calculated from expenses, harvests and sales you recorded. Estimates are shown separately."
        actions={d?.crops?.length ? <Button variant="secondary" onClick={() => downloadCsv(d.crops, "agrimind-crop-profitability.csv")}><Download className="h-4 w-4" /> Export CSV</Button> : undefined} />
      <QueryState isLoading={s.isLoading} error={s.error} onRetry={() => s.refetch()}>
        {d && !d.crops.length ? (
          <EmptyState title="No crop cycles yet" action={<Link to="/farmer/crops?new=1"><Button>Start a crop cycle</Button></Link>}>Economics appear once you record expenses, harvests and sales.</EmptyState>
        ) : d ? (
          <div className="space-y-6">
            <Alert tone="info">{d.note}</Alert>
            <Card title="Crop-wise profitability (actual)">
              <div className="mb-4 h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.crops.map((c: any) => ({ name: `${c.crop_name} #${c.crop_cycle_id}`, cost: c.total_cost, revenue: c.gross_revenue ?? 0 }))}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#efe5cc" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => money(Number(v))} />
                    <Legend />
                    <Bar dataKey="cost" name="Actual cost" fill="#8b6844" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="revenue" name="Actual revenue (0 = no sales recorded)" fill="#2c6b3a" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <Table head={["Crop", "Season", "Status", "Cost", "Revenue", "Net profit", "Per acre", "Break-even", "Planned cost (est.)", "Expected revenue (est.)"]}>
                {d.crops.map((c: any) => (
                  <tr key={c.crop_cycle_id}>
                    <Td><Link to={`/farmer/crops/${c.crop_cycle_id}`} className="text-forest-700 hover:underline">{c.crop_name}</Link></Td>
                    <Td>{label(c.season)} {c.season_year ?? ""}</Td>
                    <Td><StatusBadge status={c.status} /></Td>
                    <Td>{money(c.total_cost)}</Td>
                    <Td>{money(c.gross_revenue)}</Td>
                    <Td className={c.net_profit < 0 ? "text-red-700" : ""}>{money(c.net_profit)}</Td>
                    <Td>{money(c.profit_per_acre)}</Td>
                    <Td>{money(c.break_even_price)}/q</Td>
                    <Td className="text-earth-600">{money(c.planned_cost)}</Td>
                    <Td className="text-earth-600">{money(c.expected_revenue)}</Td>
                  </tr>
                ))}
              </Table>
            </Card>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Farm-wise">
                <Table head={["Farm", "Cycles", "Cost", "Revenue", "Net profit"]}>
                  {d.farms.map((f: any) => (
                    <tr key={f.farm_id}><Td>{f.farm_name}</Td><Td>{f.cycles}</Td><Td>{money(f.total_cost)}</Td><Td>{f.cycles_with_sales ? money(f.gross_revenue) : "Not available"}</Td><Td>{money(f.net_profit)}</Td></tr>
                  ))}
                </Table>
              </Card>
              <Card title="Season comparison">
                <Table head={["Season", "Cycles", "Cost", "Revenue", "Net"]}>
                  {d.seasons.map((x: any) => (
                    <tr key={x.season}><Td>{label(x.season)}</Td><Td>{x.cycles}</Td><Td>{money(x.total_cost)}</Td><Td>{money(x.gross_revenue)}</Td><Td>{money(x.net_profit)}</Td></tr>
                  ))}
                </Table>
              </Card>
            </div>
          </div>
        ) : null}
      </QueryState>
      <Card title="What-if calculator" className="mt-6">
        <p className="mb-3 text-sm text-earth-700">Try scenarios without saving any financial records.</p>
        <div className="grid gap-4 md:grid-cols-4">
          <Field label="Expenses (Rs, separated by commas)"><Input value={calc.expenses} onChange={(e) => setCalc({ ...calc, expenses: e.target.value })} placeholder="4000, 6000, 2500" /></Field>
          <Field label="Sale quantity"><Input type="number" value={calc.sale_quantity} onChange={(e) => setCalc({ ...calc, sale_quantity: e.target.value })} /></Field>
          <Field label="Selling price per unit (Rs)"><Input type="number" value={calc.sale_price} onChange={(e) => setCalc({ ...calc, sale_price: e.target.value })} /></Field>
          <Field label="Area (acres)"><Input type="number" value={calc.area_acres} onChange={(e) => setCalc({ ...calc, area_acres: e.target.value })} /></Field>
        </div>
        <Button className="mt-4" onClick={() => run.mutate()} loading={run.isPending}>Calculate</Button>
        {run.error && <div className="mt-3"><Alert tone="error">{errorMessage(run.error)}</Alert></div>}
        {run.data && (
          <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <Stat label="Total cost" value={money(run.data.calculator.total_cost)} />
            <Stat label="Gross revenue" value={money(run.data.calculator.gross_revenue)} />
            <Stat label="Net profit" value={money(run.data.calculator.net_profit)} />
            <Stat label="Profit per acre" value={money(run.data.calculator.profit_per_acre)} />
            <Stat label="Break-even price" value={money(run.data.calculator.break_even_price)} />
          </div>
        )}
      </Card>
    </>
  );
}
