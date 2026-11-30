import { useState } from "react";
import { ChevronDown, ChevronRight, ExternalLink } from "lucide-react";
import type { AnalysisReport } from "../../lib/types";
import { dateTime, label } from "../../lib/format";
import { Alert, Badge, Card, StatusBadge } from "../../components/ui";

export function SourceList({ sources }: { sources: Record<string, any>[] }) {
  if (!sources?.length) return <p className="text-sm text-earth-600">No external sources were used.</p>;
  return (
    <ul className="space-y-1 text-sm">
      {sources.map((s, i) => (
        <li key={i} className="flex items-start gap-1">
          <span className="text-earth-500">•</span>
          <span>
            {s.title || s.name || s.description || s.type}
            {s.publisher && <span className="text-earth-600"> — {s.publisher}</span>}
            {s.page && <span className="text-earth-600">, p.{s.page}</span>}
            {s.retrieved_at && <span className="text-earth-500"> (retrieved {dateTime(s.retrieved_at)})</span>}
            {s.url && (
              <a href={s.url} target="_blank" rel="noreferrer" className="ml-1 inline-flex items-center text-forest-700 hover:underline">
                link <ExternalLink className="ml-0.5 h-3 w-3" />
              </a>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Execution({ e }: { e: AnalysisReport["executions"][number] }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="rounded-xl border border-cream-200">
      <button className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span className="flex items-center gap-2">
          {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
          <span className="font-medium">{label(e.agent)}</span>
        </span>
        <StatusBadge status={e.status} />
      </button>
      {open && (
        <div className="space-y-3 border-t border-cream-100 px-3 py-3 text-xs">
          {!!e.missing_information.length && <div><p className="font-medium text-amber-800">Missing information</p><ul className="list-disc pl-5">{e.missing_information.map((m) => <li key={m}>{m}</li>)}</ul></div>}
          {!!e.errors.length && <div><p className="font-medium text-red-800">Errors</p><ul className="list-disc pl-5">{e.errors.map((m) => <li key={m}>{m}</li>)}</ul></div>}
          {!!e.limitations.length && <div><p className="font-medium">Limitations</p><ul className="list-disc pl-5">{e.limitations.map((m) => <li key={m}>{m}</li>)}</ul></div>}
          <div><p className="font-medium">Sources</p><SourceList sources={e.sources} /></div>
          <details>
            <summary className="cursor-pointer font-medium">Structured output</summary>
            <pre className="mt-2 max-h-80 overflow-auto rounded-lg bg-cream-50 p-2 text-[11px]">{JSON.stringify(e.output, null, 2)}</pre>
          </details>
          <p className="text-earth-500">Inputs: {JSON.stringify(e.inputs_used)} · finished {dateTime(e.finished_at)}</p>
        </div>
      )}
    </li>
  );
}

export function AnalysisReportView({ report }: { report: AnalysisReport }) {
  const r = report.report;
  const ai = r.ai_summary;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2 text-sm text-earth-700">
        <StatusBadge status={report.status} /> {dateTime(report.created_at)} · {r.workflow?.engine} · {r.workflow?.trace?.length ?? 0} steps ·{" "}
        {r.workflow?.checkpoints_recorded ?? 0} checkpoints · {report.duration_ms ?? "?"} ms
        {r.crop_cycle && <Badge tone="green">{r.crop_cycle.crop_name}</Badge>}
        {r.farm && <Badge>{r.farm.name}</Badge>}
      </div>
      <Card title="AI summary (Groq)">
        {ai?.status === "ok" ? (
          <div className="prose-ai whitespace-pre-wrap text-sm leading-relaxed text-forest-900">{ai.text}</div>
        ) : (
          <Alert tone="warning" title={ai?.status === "not_configured" ? "AI service not configured" : "AI service unavailable"}>
            {ai?.message} The rule-based findings below are still computed from your records and live data.
          </Alert>
        )}
        {ai?.model && <p className="mt-2 text-xs text-earth-500">Model: {ai.model}. The summary explains the structured findings below and is constrained not to invent data.</p>}
      </Card>
      <Card title="Prioritised recommendations">
        {!r.recommendations.length ? (
          <p className="text-sm text-earth-600">No actionable recommendations from the available data.</p>
        ) : (
          <ul className="space-y-3">
            {r.recommendations.map((rec, i) => (
              <li key={i} className="rounded-xl border border-cream-200 p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={rec.priority} />
                  <span className="font-medium">{rec.title}</span>
                  <Badge tone="blue">{r.labels?.[rec.basis] ?? label(rec.basis)}</Badge>
                </div>
                <p className="mt-1 text-sm text-earth-700">{rec.detail}</p>
                {!!rec.evidence?.length && <p className="mt-1 text-xs text-earth-500">Evidence: {rec.evidence.join(" · ")}</p>}
              </li>
            ))}
          </ul>
        )}
      </Card>
      {!!r.conflicts?.length && (
        <Card title="Conflicting signals">
          {r.conflicts.map((c, i) => <Alert key={i} tone="warning" title={c.between.map(label).join(" vs ")}>{c.detail}</Alert>)}
        </Card>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Missing information">
          {!r.missing_information.length ? <p className="text-sm text-earth-600">Nothing important was missing.</p> : (
            <ul className="list-disc space-y-1 pl-5 text-sm">{r.missing_information.map((m) => <li key={m}>{m}</li>)}</ul>
          )}
        </Card>
        <Card title="Sources"><SourceList sources={r.sources} /></Card>
      </div>
      <Card title="Agent executions (LangGraph)">
        <ul className="space-y-2">{report.executions.map((e, i) => <Execution key={i} e={e} />)}</ul>
        <p className="mt-3 text-xs text-earth-500">Workflow path: {r.workflow?.trace?.map((t) => t.node).join(" → ")}</p>
      </Card>
    </div>
  );
}
