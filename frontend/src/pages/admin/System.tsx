import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity } from "lucide-react";
import { api } from "../../lib/api";
import { dateTime } from "../../lib/format";
import { Badge, Button, Card, PageHeader, QueryState, StatusBadge, Table, Td } from "../../components/ui";

export default function AdminSystem() {
  const [live, setLive] = useState(false);
  const q = useQuery({ queryKey: ["admin-health", live], queryFn: async () => (await api.get("/admin/system-health", { params: { live } })).data });
  const d = q.data;
  const yes = (b: boolean) => (b ? <Badge tone="green">Configured</Badge> : <Badge tone="amber">Not configured</Badge>);
  return (
    <>
      <PageHeader title="System health" actions={<Button variant="secondary" loading={q.isFetching && live} onClick={() => { setLive(true); q.refetch(); }}><Activity className="h-4 w-4" /> Run live integration checks</Button>} />
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>
        {d && (
          <div className="space-y-6">
            <Card title="Integrations">
              <Table head={["Service", "Status", "Details"]}>
                <tr><Td>Database</Td><Td><StatusBadge status={d.database.status} /></Td><Td>{d.database.dialect}</Td></tr>
                <tr><Td>Groq LLM</Td><Td>{yes(d.integrations.groq.configured)}</Td><Td>{d.integrations.groq.model ?? "—"}{d.integrations.groq.live_check && <> · live: <StatusBadge status={d.integrations.groq.live_check.status} /> {d.integrations.groq.live_check.error ?? `${d.integrations.groq.live_check.latency_ms} ms`}</>}</Td></tr>
                <tr><Td>Groq vision</Td><Td>{yes(d.integrations.groq.vision_configured)}</Td><Td>{d.integrations.groq.vision_model ?? "—"}</Td></tr>
                <tr><Td>Weather (Open-Meteo)</Td><Td>{yes(true)}</Td><Td>{d.integrations.weather.live_check ? <>live: <StatusBadge status={d.integrations.weather.live_check.status} /> {d.integrations.weather.live_check.error ?? ""}</> : "Run live checks to test"}</Td></tr>
                <tr><Td>Market prices (data.gov.in)</Td><Td>{yes(d.integrations.market_prices.configured)}</Td><Td>{d.integrations.market_prices.provider}</Td></tr>
                <tr><Td>Email</Td><Td>{yes(d.integrations.email.configured)}</Td><Td>{d.integrations.email.backend}{d.integrations.email.note ? ` · ${d.integrations.email.note}` : ""}</Td></tr>
                <tr><Td>Embeddings</Td><Td>{yes(true)}</Td><Td>{d.integrations.embeddings.backend}</Td></tr>
              </Table>
            </Card>
            <Card title="Recent warnings and errors (this server process)">
              {!d.recent_errors.length ? <p className="text-sm text-earth-600">No warnings or errors recorded since the server started.</p> : (
                <Table head={["Time", "Level", "Logger", "Message"]}>
                  {d.recent_errors.map((e: any, i: number) => (
                    <tr key={i}><Td>{dateTime(e.time)}</Td><Td><StatusBadge status={e.level === "ERROR" ? "failed" : "partial"} /></Td><Td>{e.logger}</Td><Td className="whitespace-normal text-xs">{e.message}</Td></tr>
                  ))}
                </Table>
              )}
            </Card>
          </div>
        )}
      </QueryState>
    </>
  );
}
