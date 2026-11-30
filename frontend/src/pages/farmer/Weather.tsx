import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { RefreshCw } from "lucide-react";
import { api } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { useFarms } from "../../lib/hooks";
import { date, dateTime, NA } from "../../lib/format";
import { Alert, Badge, Button, Card, EmptyState, PageHeader, QueryState, Select, Stat, StatusBadge, Table, Td } from "../../components/ui";

export default function Weather() {
  const { t } = useI18n();
  const farms = useFarms();
  const [farmId, setFarmId] = useState<number | null>(null);
  useEffect(() => {
    if (!farmId && farms.data?.length) setFarmId(farms.data[0].id);
  }, [farms.data, farmId]);
  const [refresh, setRefresh] = useState(0);
  const w = useQuery({
    queryKey: ["weather-forecast", farmId, refresh],
    queryFn: async () => (await api.get("/weather/forecast", { params: { farm_id: farmId, refresh: refresh > 0 } })).data,
    enabled: !!farmId,
  });
  const d = w.data;
  const chart = d?.daily?.map((x: any) => ({ date: x.date.slice(5), max: x.temperature_2m_max, min: x.temperature_2m_min, rain: x.precipitation_sum, et0: x.et0_fao_evapotranspiration }));

  return (
    <>
      <PageHeader title={t("weather")} subtitle="Live forecasts from Open-Meteo for your farm coordinates. Never simulated."
        actions={farmId ? <Button variant="secondary" onClick={() => setRefresh((r) => r + 1)}><RefreshCw className="h-4 w-4" /> Refresh</Button> : undefined} />
      {!farms.isLoading && !farms.data?.length ? (
        <EmptyState title={t("noFarm")} action={<Link to="/farmer/farms?new=1"><Button>{t("addFarm")}</Button></Link>} />
      ) : (
        <>
          <div className="mb-4 max-w-xs">
            <Select value={farmId ?? ""} onChange={(e) => setFarmId(Number(e.target.value))} options={(farms.data || []).map((f) => ({ value: f.id, label: f.name }))} />
          </div>
          <QueryState isLoading={w.isLoading} error={w.error} onRetry={() => w.refetch()}>
            {d && d.status !== "current" ? (
              <div className="space-y-4">
                <Alert tone="warning" title="Weather unavailable" onRetry={() => setRefresh((r) => r + 1)}>{d.reason}</Alert>
                {d.last_successful && (
                  <Card title={<span>Last retrieved data <Badge tone="amber">Historical</Badge></span>}>
                    <p className="text-sm text-earth-700">{d.last_successful.note} Retrieved {dateTime(d.last_successful.retrieved_at)}.</p>
                    <p className="mt-2 text-sm">Temperature then: {d.last_successful.data.current.temperature_c ?? NA}°C, humidity {d.last_successful.data.current.relative_humidity_pct ?? NA}%.</p>
                  </Card>
                )}
              </div>
            ) : d ? (
              <div className="space-y-6">
                <p className="text-xs text-earth-600">Source: {d.source.name} ({d.source.license}) · retrieved {dateTime(d.retrieved_at)}{d.cached ? " (cached)" : ""}</p>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  {d.daily.slice(0, 4).map((x: any) => (
                    <Stat key={x.date} label={date(x.date)} value={`${x.temperature_2m_min ?? NA}–${x.temperature_2m_max ?? NA}°C`}
                      hint={`Rain ${x.precipitation_sum ?? NA} mm (${x.precipitation_probability_max ?? NA}%) · wind ≤ ${x.wind_speed_10m_max ?? NA} km/h`} />
                  ))}
                </div>
                <Card title="7-day forecast">
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <ComposedChart data={chart}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#efe5cc" />
                        <XAxis dataKey="date" tick={{ fontSize: 12 }} />
                        <YAxis yAxisId="t" tick={{ fontSize: 12 }} unit="°" />
                        <YAxis yAxisId="r" orientation="right" tick={{ fontSize: 12 }} unit="mm" />
                        <Tooltip />
                        <Legend />
                        <Bar yAxisId="r" dataKey="rain" name="Rain (mm)" fill="#7cbf4a" />
                        <Bar yAxisId="r" dataKey="et0" name="Reference ET0 (mm)" fill="#a9825a" />
                        <Line yAxisId="t" type="monotone" dataKey="max" name="Max °C" stroke="#8b6844" strokeWidth={2} />
                        <Line yAxisId="t" type="monotone" dataKey="min" name="Min °C" stroke="#2c6b3a" strokeWidth={2} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                </Card>
                <div className="grid gap-6 lg:grid-cols-2">
                  <Card title="Spraying window">
                    <Table head={["Date", "Suitable", "Reason"]}>
                      {d.spraying_window.map((s: any) => (
                        <tr key={s.date}>
                          <Td>{date(s.date)}</Td>
                          <Td>{s.suitable === null ? "Unknown" : s.suitable ? <Badge tone="green">Yes</Badge> : <Badge tone="red">Avoid</Badge>}</Td>
                          <Td className="whitespace-normal text-xs">{s.reasons.join("; ") || "—"}</Td>
                        </tr>
                      ))}
                    </Table>
                    <p className="mt-2 text-xs text-earth-600">Generic thresholds (wind &gt; 15 km/h, rain probability ≥ 60%). Always follow the product label.</p>
                  </Card>
                  <Card title={<span>Disease-conducive weather <StatusBadge status={d.disease_weather_risk.level} /></span>}>
                    <p className="text-sm">{d.disease_weather_risk.basis}</p>
                    <p className="mt-2 text-sm">Conducive days: {d.disease_weather_risk.conducive_days?.length ? d.disease_weather_risk.conducive_days.map(date).join(", ") : "none in the forecast"}</p>
                    <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-earth-600">
                      {(d.disease_weather_risk.limitations || []).map((l: string) => <li key={l}>{l}</li>)}
                    </ul>
                  </Card>
                </div>
              </div>
            ) : null}
          </QueryState>
        </>
      )}
    </>
  );
}
