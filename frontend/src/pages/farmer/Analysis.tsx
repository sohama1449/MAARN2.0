import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Gauge } from "lucide-react";
import { api, errorMessage } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import type { AnalysisReport } from "../../lib/types";
import { OPEN_CYCLE_STATUSES, useCycles, useFarms } from "../../lib/hooks";
import { dateTime, label } from "../../lib/format";
import { Alert, Button, Card, EmptyState, Field, PageHeader, QueryState, Select, StatusBadge, Table, Td, Textarea } from "../../components/ui";
import { AnalysisReportView } from "./AnalysisView";

export default function Analysis() {
  const { t, lang } = useI18n();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const farms = useFarms();
  const [farmId, setFarmId] = useState(params.get("farm") ?? "");
  const cycles = useCycles(farmId ? { farm_id: Number(farmId), status: OPEN_CYCLE_STATUSES } : { status: OPEN_CYCLE_STATUSES });
  const [cycleId, setCycleId] = useState(params.get("cycle") ?? "");
  const [question, setQuestion] = useState("");
  useEffect(() => {
    if (!farmId && farms.data?.length) setFarmId(String(farms.data[0].id));
  }, [farms.data, farmId]);
  const history = useQuery({ queryKey: ["analysis-history"], queryFn: async () => (await api.get("/analysis/history")).data as any[] });
  const run = useMutation({
    mutationFn: async () =>
      (await api.post<AnalysisReport>("/analysis/run", { farm_id: farmId ? Number(farmId) : undefined, crop_cycle_id: cycleId ? Number(cycleId) : undefined, question: question.trim() || undefined, language: lang })).data,
    onSuccess: (data) => {
      qc.invalidateQueries({ queryKey: ["analysis-history"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      nav(`/farmer/analysis/${data.id}`);
    },
  });

  return (
    <>
      <PageHeader title={t("analysis")} subtitle="Runs the LangGraph multi-agent workflow over your farm records, live weather, soil tests, market data and the knowledge base." />
      {!farms.isLoading && !farms.data?.length ? (
        <EmptyState title={t("noFarm")} action={<Link to="/farmer/farms?new=1"><Button>{t("addFarm")}</Button></Link>} />
      ) : (
        <div className="space-y-6">
          <Card title="New analysis">
            <div className="grid gap-4 md:grid-cols-3">
              <Field label="Farm"><Select value={farmId} onChange={(e) => { setFarmId(e.target.value); setCycleId(""); }} options={(farms.data || []).map((f) => ({ value: f.id, label: f.name }))} /></Field>
              <Field label="Crop cycle"><Select value={cycleId} onChange={(e) => setCycleId(e.target.value)} placeholder="Latest open crop on this farm" options={(cycles.data || []).map((c) => ({ value: c.id, label: c.crop_name }))} /></Field>
              <Field label="Focus question (optional)" hint="Leave empty for a full farm analysis"><Textarea rows={2} value={question} onChange={(e) => setQuestion(e.target.value)} /></Field>
            </div>
            {run.error && <div className="mt-3"><Alert tone="error">{errorMessage(run.error)}</Alert></div>}
            <Button className="mt-4" loading={run.isPending} onClick={() => run.mutate()}><Gauge className="h-4 w-4" /> {t("runAnalysis")}</Button>
            {run.isPending && <p className="mt-2 text-xs text-earth-600">Running agents (weather, soil, pest risk, irrigation, nutrients, market, economics, harvest)…</p>}
          </Card>
          <Card title="Analysis history">
            <QueryState isLoading={history.isLoading} error={history.error} onRetry={() => history.refetch()}>
              {!history.data?.length ? <p className="text-sm text-earth-600">{t("noAnalysis")}</p> : (
                <Table head={["Date", "Type", "Status", "Recommendations", "AI summary", ""]}>
                  {history.data.map((h) => (
                    <tr key={h.id}>
                      <Td>{dateTime(h.created_at)}</Td>
                      <Td>{label(h.report_type)}</Td>
                      <Td><StatusBadge status={h.status} /></Td>
                      <Td>{h.recommendations}</Td>
                      <Td><StatusBadge status={h.ai_summary_status} /></Td>
                      <Td>{h.report_type === "farm_analysis" && <Link className="text-forest-700 hover:underline" to={`/farmer/analysis/${h.id}`}>Open</Link>}</Td>
                    </tr>
                  ))}
                </Table>
              )}
            </QueryState>
          </Card>
        </div>
      )}
    </>
  );
}

export function AnalysisDetail() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["analysis", id], queryFn: async () => (await api.get<AnalysisReport>(`/analysis/${id}`)).data });
  return (
    <>
      <PageHeader title="Farm analysis report" actions={<Link to="/farmer/analysis"><Button variant="secondary">Back</Button></Link>} />
      <QueryState isLoading={q.isLoading} error={q.error} onRetry={() => q.refetch()}>{q.data && <AnalysisReportView report={q.data} />}</QueryState>
    </>
  );
}
