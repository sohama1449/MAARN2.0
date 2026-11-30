import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, CalendarDays, CloudSun, Gauge, MapPinned, Sprout, Store } from "lucide-react";
import { api } from "../../lib/api";
import { useAuth } from "../../auth/AuthContext";
import { useI18n } from "../../lib/i18n";
import { date, label, money, NA, num } from "../../lib/format";
import { Alert, Badge, Button, Card, EmptyState, PageHeader, QueryState, Skeleton, Stat, StatusBadge } from "../../components/ui";

function FarmWeather({ farmId, name }: { farmId: number; name: string }) {
  const q = useQuery({
    queryKey: ["weather-current", farmId],
    queryFn: async () => (await api.get(`/weather/current`, { params: { farm_id: farmId } })).data,
    staleTime: 10 * 60 * 1000,
  });
  if (q.isLoading) return <Skeleton className="h-16" />;
  const w = q.data;
  if (!w || w.status !== "current")
    return (
      <div className="rounded-xl border border-cream-200 p-3 text-sm">
        <p className="font-medium">{name}</p>
        <p className="text-earth-600">Weather unavailable{w?.reason ? `: ${w.reason}` : ""}</p>
      </div>
    );
  const c = w.current;
  return (
    <div className="rounded-xl border border-cream-200 p-3 text-sm">
      <p className="font-medium">{name}</p>
      <p className="text-2xl font-semibold text-forest-900">{c.temperature_c ?? NA}°C</p>
      <p className="text-earth-600">Humidity {c.relative_humidity_pct ?? NA}% · Wind {c.wind_speed_kmh ?? NA} km/h · Rain {c.precipitation_mm ?? NA} mm</p>
      <p className="mt-1 text-xs text-earth-500">Open-Meteo · observed {c.observed_at ?? NA}</p>
    </div>
  );
}

export default function FarmerDashboard() {
  const { user } = useAuth();
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["dashboard", "farmer"], queryFn: async () => (await api.get("/dashboard/farmer")).data });
  const d = q.data;

  return (
    <>
      <PageHeader
        title={`${t("welcome")}, ${user?.full_name?.split(" ")[0] ?? ""}`}
        subtitle={user?.farmer_profile ? `${user.farmer_profile.village}, ${user.farmer_profile.district}, ${user.farmer_profile.state}` : undefined}
        actions={
          d?.farms?.length ? (
            <Link to="/farmer/analysis"><Button><Gauge className="h-4 w-4" /> {t("runAnalysis")}</Button></Link>
          ) : null
        }
      />
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {d && !d.farms.length ? (
          <EmptyState
            icon={<MapPinned className="h-10 w-10" />}
            title={t("noFarm")}
            action={<Link to="/farmer/farms?new=1"><Button>{t("addFarm")}</Button></Link>}
          >
            {user?.farmer_profile?.initial_farm_name && <>You mentioned “{user.farmer_profile.initial_farm_name}” during registration — we'll prefill it.</>}
          </EmptyState>
        ) : d ? (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Farms" value={d.farms.length} />
              <Stat label={t("activeCrops")} value={d.active_crops.length} />
              <Stat label="Actual expenses (open crops)" value={money(d.open_season_actual_expenses)} hint="From your expense records" />
              <Stat label="Marketplace" value={`${d.marketplace.active_listings} listings`} hint={`${d.marketplace.open_enquiries} open enquiries · ${d.marketplace.open_orders} open orders`} />
            </div>

            <div className="grid gap-6 lg:grid-cols-3">
              <Card title={<span className="flex items-center gap-2"><Sprout className="h-4 w-4" />{t("activeCrops")}</span>} className="lg:col-span-2"
                actions={<Link to="/farmer/crops" className="text-sm text-forest-700 hover:underline">All crop cycles</Link>}>
                {!d.active_crops.length ? (
                  <EmptyState title={t("noCrop")} action={<Link to="/farmer/crops?new=1"><Button size="sm">Start a crop cycle</Button></Link>} />
                ) : (
                  <ul className="divide-y divide-cream-100">
                    {d.active_crops.map((c: any) => (
                      <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                        <div>
                          <Link to={`/farmer/crops/${c.id}`} className="font-medium text-forest-800 hover:underline">{c.crop_name}{c.variety_name ? ` · ${c.variety_name}` : ""}</Link>
                          <p className="text-xs text-earth-600">Stage: {c.current_stage ?? "not recorded"} · Sown {date(c.sowing_date)} · Expected harvest {date(c.expected_harvest_date)}</p>
                        </div>
                        <div className="text-right text-xs">
                          <StatusBadge status={c.status} />
                          <p className="mt-1 text-earth-700">Cost so far {money(c.economics.total_cost)}</p>
                          <p className="text-earth-500">Expected revenue (estimate): {money(c.expected_revenue)}</p>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
              <Card title={<span className="flex items-center gap-2"><CloudSun className="h-4 w-4" />{t("weather")}</span>}>
                <div className="space-y-3">
                  {d.farms.map((f: any) =>
                    f.has_coordinates ? (
                      <FarmWeather key={f.id} farmId={f.id} name={f.name} />
                    ) : (
                      <div key={f.id} className="rounded-xl border border-cream-200 p-3 text-sm">
                        <p className="font-medium">{f.name}</p>
                        <p className="text-earth-600">Add coordinates to this farm to see weather. <Link to={`/farmer/farms/${f.id}`} className="underline">Edit farm</Link></p>
                      </div>
                    ),
                  )}
                </div>
              </Card>
            </div>

            <div className="grid gap-6 lg:grid-cols-3">
              <Card title={<span className="flex items-center gap-2"><CalendarDays className="h-4 w-4" />{t("upcoming")}</span>}
                actions={<Link to="/farmer/calendar" className="text-sm text-forest-700 hover:underline">Calendar</Link>}>
                {!d.upcoming_activities.length ? (
                  <p className="text-sm text-earth-600">No planned activities in the next 14 days.</p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {d.upcoming_activities.map((a: any) => (
                      <li key={a.id} className="flex items-center justify-between gap-2">
                        <span>{a.title} <span className="text-earth-500">({label(a.activity_type)})</span></span>
                        {a.overdue ? <Badge tone="red">Overdue {date(a.scheduled_date)}</Badge> : <Badge tone="blue">{date(a.scheduled_date)}</Badge>}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
              <Card title={<span className="flex items-center gap-2"><AlertCircle className="h-4 w-4" />Crop health observations</span>}>
                {!d.recent_observations.length ? (
                  <p className="text-sm text-earth-600">No observations recorded yet.</p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {d.recent_observations.map((o: any) => (
                      <li key={o.id} className="flex justify-between gap-2">
                        <span>{label(o.type)}{o.name ? `: ${o.name}` : ""} <span className="text-earth-500">{date(o.observed_on)}</span></span>
                        <StatusBadge status={o.severity} />
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
              <Card title={t("recommendations")} actions={<Link to="/farmer/analysis" className="text-sm text-forest-700 hover:underline">History</Link>}>
                {!d.recommendations.length ? (
                  <p className="text-sm text-earth-600">{t("noAnalysis")}</p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {d.recommendations.map((r: any) => (
                      <li key={r.id}>
                        <Link to={`/farmer/analysis/${r.report_id}`} className="flex items-start justify-between gap-2 hover:underline">
                          <span>{r.title}</span>
                          <StatusBadge status={r.priority} />
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Soil information">
                <ul className="space-y-2 text-sm">
                  {d.farms.map((f: any) => (
                    <li key={f.id} className="flex justify-between">
                      <span>{f.name}</span>
                      <span className="text-earth-700">
                        {f.latest_soil ? `Tested ${date(f.latest_soil.tested_on)} · pH ${num(f.latest_soil.ph)}` : <Link to={`/farmer/farms/${f.id}`} className="underline">Add soil test</Link>}
                      </span>
                    </li>
                  ))}
                </ul>
              </Card>
              <Card title={<span className="flex items-center gap-2"><Store className="h-4 w-4" />{t("mandi")}</span>}>
                {d.marketplace.open_enquiries > 0 ? (
                  <Alert tone="info">You have {d.marketplace.open_enquiries} open buyer enquiries. <Link to="/farmer/mandi" className="underline">Respond now</Link></Alert>
                ) : (
                  <p className="text-sm text-earth-600">Record a harvest, then list available produce for verified buyers.</p>
                )}
              </Card>
            </div>
          </div>
        ) : null}
      </QueryState>
    </>
  );
}
