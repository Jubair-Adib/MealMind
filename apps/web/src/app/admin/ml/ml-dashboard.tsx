"use client";

import { FlaskConical, Power, RotateCcw, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateTime } from "@/lib/format";
import { ApiError } from "@/services/api-client";
import { getModel, listModels, rollbackModel, setActiveModel } from "@/services/ml-admin";
import type { MetricCell, ModelDetail, ModelList, ModelSummary } from "@/types/api";

type Diff = { mean_diff: number; ci_low: number; ci_high: number };
type Headline = { ml: MetricCell; weighted_baseline: MetricCell; difference: Diff };
type MethodTable = Record<string, Record<string, MetricCell>>;
interface Evaluation {
  notice?: string;
  selected_family?: string;
  baselines?: Record<string, string>;
  families?: Record<string, string>;
  trials?: Record<string, unknown>[];
  summary?: { validation?: Record<string, unknown>; position_propensity?: Record<string, number> };
  splits?: Record<string, unknown>;
  test?: Record<string, { methods: MethodTable; paired_vs_weighted_baseline?: unknown }>;
  cross_validation?: {
    folds: number;
    students: number;
    protocols: Record<string, { headline: Record<string, Headline> }>;
  };
  feature_importance?: {
    groups: Record<string, { mean: number; std: number }>;
    group_labels: Record<string, string>;
    method: string;
  };
  analysis_test?: Record<
    string,
    {
      students?: number;
      by_archetype?: Record<string, { students: number; "mean_ndcg@10_difference": number }>;
      "ndcg@10_difference_per_student"?: Record<string, number>;
    }
  >;
}

interface Protocol {
  key: string;
  label: string;
  metric: string;
  help: string;
}
const COLD: Protocol = {
  key: "cold_start",
  label: "Cold start",
  metric: "ndcg@10",
  help: "Unseen students with no history; every eligible place; hidden-utility relevance.",
};
const PROTOCOLS: Protocol[] = [
  COLD,
  {
    key: "warm_start",
    label: "Warm start",
    metric: "ndcg@10",
    help: "Unseen students with their own logged history; places shown before are excluded.",
  },
  {
    key: "logged_hidden_utility",
    label: "Logged slates (utility)",
    metric: "ndcg@10",
    help: "Held-out logged slates of 10, judged by hidden utility instead of clicks.",
  },
  {
    key: "logged",
    label: "Logged clicks (IPS)",
    metric: "ips_ndcg@10",
    help: "Held-out logged slates judged by observed clicks, position-bias corrected (IPS).",
  },
];
const PROTOCOL_LABEL = Object.fromEntries(PROTOCOLS.map((p) => [p.key, p.label]));

const fmt = (v: number, d = 3) => v.toFixed(d);
const signed = (v: number, d = 3) => `${v >= 0 ? "+" : ""}${v.toFixed(d)}`;

function SyntheticBanner() {
  return (
    <p
      className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm"
      data-testid="synthetic-experiment-banner"
    >
      <FlaskConical className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <span>
        <span className="font-semibold">Synthetic-data experiments.</span> Students, places,
        interactions and the ground truth are generated. These results show that the pipeline learns
        the structure the simulator contains; they are not evidence of real-world accuracy.
        Real-data evaluation will be reported separately.
      </span>
    </p>
  );
}

function Bar({ value, max, muted }: { value: number; max: number; muted?: boolean }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-muted" aria-hidden="true">
      <div
        className={`h-full rounded-full ${muted ? "bg-muted-foreground/50" : "bg-primary"}`}
        style={{ width: `${Math.max(0, Math.min(1, value / (max || 1))) * 100}%` }}
      />
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-(--radius-surface) border bg-card p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="text-lg font-semibold tabular-nums">{value}</p>
    </div>
  );
}

export function MLDashboard() {
  const [list, setList] = useState<ModelList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<ModelDetail | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [protocol, setProtocol] = useState("cold_start");

  const [version, setVersion] = useState(0);
  const load = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    let cancelled = false;
    listModels()
      .then((data) => {
        if (cancelled) return;
        setError(null);
        setList(data);
        setSelected((s) => s ?? data.active_version ?? data.models[0]?.version ?? null);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Could not load.");
      });
    return () => {
      cancelled = true;
    };
  }, [version]);

  useEffect(() => {
    if (!selected) return;
    let cancelled = false;
    getModel(selected)
      .then((d) => !cancelled && setDetail(d))
      .catch(() => !cancelled && setDetail(null));
    return () => {
      cancelled = true;
    };
  }, [selected]);

  async function act(fn: () => Promise<ModelList>, done: string) {
    setBusy(true);
    setMessage(null);
    try {
      const data = await fn();
      setList(data);
      setMessage(done);
      setReason("");
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "The action failed.");
    } finally {
      setBusy(false);
    }
  }

  const evaluation = (detail?.evaluation ?? {}) as Evaluation;
  const reasonOk = reason.trim().length >= 3;

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!list) return <Skeleton className="h-96 w-full rounded-xl" />;

  return (
    <div className="space-y-8">
      <SyntheticBanner />

      <section aria-labelledby="serving-heading" className="space-y-3 rounded-xl border p-4">
        <h2 id="serving-heading" className="flex items-center gap-2 font-semibold">
          <ShieldCheck className="size-4" aria-hidden="true" /> Serving now
        </h2>
        {list.serving.available ? (
          <p className="text-sm">
            <span className="font-medium">{list.serving.model_label}</span>{" "}
            <span className="font-mono text-xs">{list.serving.model_version}</span> ranks “Best
            overall” recommendations. Every other mode, and any failure, uses the weighted engine.
          </p>
        ) : (
          <p className="text-sm" data-testid="serving-fallback">
            <span className="font-medium">Weighted engine (fallback).</span>{" "}
            {list.serving.fallback_message}
          </p>
        )}
        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-56 flex-1 space-y-1">
            <Label htmlFor="ml-reason">Reason (recorded in the audit log)</Label>
            <Input
              id="ml-reason"
              value={reason}
              onChange={(e) => setReason(e.target.value.slice(0, 500))}
              placeholder="e.g. new version passed review"
              className="h-10"
            />
          </div>
          <Button
            type="button"
            variant="outline"
            className="h-10"
            disabled={busy || !reasonOk || !list.active_version}
            onClick={() => act(() => setActiveModel(null, reason), "Learned ranking turned off.")}
          >
            <Power className="size-4" aria-hidden="true" /> Turn off
          </Button>
          <Button
            type="button"
            variant="outline"
            className="h-10"
            disabled={busy || !reasonOk}
            onClick={() => act(() => rollbackModel(reason), "Rolled back to the previous version.")}
          >
            <RotateCcw className="size-4" aria-hidden="true" /> Roll back
          </Button>
        </div>
        {message ? (
          <p role="status" className="text-sm text-muted-foreground">
            {message}
          </p>
        ) : null}
      </section>

      <section aria-labelledby="versions-heading" className="space-y-3">
        <h2 id="versions-heading" className="font-semibold">
          Model versions ({list.models.length})
        </h2>
        {list.models.length === 0 ? (
          <EmptyState title="No trained models yet">
            Run <code>make ml-train</code> to train and evaluate a ranker on the synthetic dataset.
          </EmptyState>
        ) : (
          <div className="relative overflow-x-auto rounded-lg border">
            <table className="w-full min-w-[640px] text-sm">
              <caption className="sr-only">Trained model versions</caption>
              <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="p-2 font-medium">Version</th>
                  <th className="p-2 font-medium">Model</th>
                  <th className="p-2 font-medium">Trained</th>
                  <th className="p-2 font-medium">Data</th>
                  <th className="p-2 font-medium">Status</th>
                  <th className="p-2 font-medium">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {list.models.map((m) => (
                  <VersionRow
                    key={m.version}
                    m={m}
                    selected={m.version === selected}
                    busy={busy}
                    reasonOk={reasonOk}
                    onView={() => setSelected(m.version)}
                    onActivate={() =>
                      act(() => setActiveModel(m.version, reason), `Activated ${m.version}.`)
                    }
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {detail ? (
        <ModelDetailView
          detail={detail}
          evaluation={evaluation}
          protocol={protocol}
          setProtocol={setProtocol}
        />
      ) : null}

      <section aria-labelledby="history-heading" className="space-y-3">
        <h2 id="history-heading" className="font-semibold">
          Training and activation history
        </h2>
        <ol className="space-y-2 text-sm">
          {list.models.map((m) => (
            <li key={`t-${m.version}`} className="flex flex-wrap gap-x-2 text-muted-foreground">
              <span className="text-foreground">Trained</span>
              <span className="font-mono text-xs">{m.version}</span>
              <span>· {formatDateTime(m.trained_at)}</span>
              <span>· {m.promotion_gate.passed ? "gate passed" : "gate not passed"}</span>
            </li>
          ))}
          {list.activations.map((a) => (
            <li key={a.id} className="flex flex-wrap gap-x-2 text-muted-foreground">
              <span className="text-foreground capitalize">{a.action}</span>
              <span className="font-mono text-xs">{a.model_version ?? "weighted engine"}</span>
              <span>· {formatDateTime(a.created_at)}</span>
              <span>· {a.actor_display}</span>
              <span>· “{a.reason}”</span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function VersionRow({
  m,
  selected,
  busy,
  reasonOk,
  onView,
  onActivate,
}: {
  m: ModelSummary;
  selected: boolean;
  busy: boolean;
  reasonOk: boolean;
  onView: () => void;
  onActivate: () => void;
}) {
  const counts = (m.dataset.counts ?? {}) as Record<string, number>;
  return (
    <tr className={`border-t ${selected ? "bg-accent/40" : ""}`}>
      <td className="p-2 font-mono text-xs">{m.version}</td>
      <td className="p-2">{m.model_label}</td>
      <td className="p-2 whitespace-nowrap">{formatDateTime(m.trained_at)}</td>
      <td className="p-2 text-xs text-muted-foreground">
        {m.trained_on} · {counts.students ?? "?"} students · {counts.impressions ?? "?"} impressions
      </td>
      <td className="space-x-1 p-2">
        {m.active ? <Badge>Active</Badge> : null}
        <Badge variant={m.promotion_gate.passed ? "outline" : "secondary"}>
          {m.promotion_gate.passed ? "Gate passed" : "Gate not passed"}
        </Badge>
        {m.loadable ? null : <Badge variant="destructive">{m.load_error}</Badge>}
      </td>
      <td className="space-x-1 p-2 text-right whitespace-nowrap">
        <Button type="button" size="sm" variant="ghost" onClick={onView} aria-pressed={selected}>
          View
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={busy || m.active || !m.loadable || !m.promotion_gate.passed || !reasonOk}
          onClick={onActivate}
        >
          Activate
        </Button>
      </td>
    </tr>
  );
}

function ModelDetailView({
  detail,
  evaluation,
  protocol,
  setProtocol,
}: {
  detail: ModelDetail;
  evaluation: Evaluation;
  protocol: string;
  setProtocol: (p: string) => void;
}) {
  const s = detail.summary;
  const counts = (s.dataset.counts ?? {}) as Record<string, number>;
  const splits = (evaluation.splits ?? {}) as Record<string, unknown>;
  const students = (splits.students ?? {}) as Record<string, number>;
  const cv = evaluation.cross_validation;
  const current = PROTOCOLS.find((p) => p.key === protocol) ?? COLD;
  const labels: Record<string, string> = {
    ...(evaluation.baselines ?? {}),
    ...(evaluation.families ?? {}),
  };
  const rows = useMemo(() => {
    const table = evaluation.test?.[current.key]?.methods ?? {};
    const out: { name: string; cell: MetricCell }[] = [];
    for (const [name, metrics] of Object.entries(table)) {
      const cell = metrics[current.metric];
      if (cell) out.push({ name, cell });
    }
    return out.sort((a, b) => b.cell.mean - a.cell.mean);
  }, [evaluation.test, current.key, current.metric]);
  const best = rows[0]?.cell.mean ?? 1;
  const importance = Object.entries(evaluation.feature_importance?.groups ?? {}).sort(
    (a, b) => b[1].mean - a[1].mean,
  );
  const maxImp = Math.max(...importance.map(([, v]) => v.mean), 1e-6);
  const cold = evaluation.analysis_test?.cold_start;
  const warm = evaluation.analysis_test?.warm_start;

  return (
    <section aria-labelledby="detail-heading" className="space-y-6">
      <div>
        <h2 id="detail-heading" className="font-semibold">
          {s.model_label} <span className="font-mono text-xs">{s.version}</span>
        </h2>
        <p className="text-sm text-muted-foreground">
          Objective {s.objective} · {s.feature_count} features ({s.feature_version}) · seed{" "}
          {String(detail.training_config.seed ?? "?")} · scikit-learn{" "}
          {detail.runtime.scikit_learn ?? "?"}
        </p>
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Synthetic students" value={counts.students ?? "?"} />
        <Stat label="Sessions" value={counts.sessions ?? "?"} />
        <Stat label="Impressions" value={counts.impressions ?? "?"} />
        <Stat label="Clicks" value={counts.events_click ?? "?"} />
        <Stat
          label="Train / validation / test"
          value={`${students.train ?? "?"} / ${students.validation ?? "?"} / ${students.test ?? "?"}`}
        />
        <Stat label="Final training rows" value={String(splits.final_training_rows ?? "?")} />
        <Stat label="Places (fictional)" value={counts.places ?? "?"} />
        <Stat label="Promotion gate" value={s.promotion_gate.passed ? "Passed" : "Not passed"} />
      </div>

      {cv ? (
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">
            ML vs. weighted baseline — {cv.folds}-fold user-grouped cross-validation ({cv.students}{" "}
            students, each evaluated once as unseen)
          </h3>
          <div className="relative overflow-x-auto rounded-lg border">
            <table className="w-full min-w-[560px] text-sm">
              <caption className="sr-only">Cross-validated comparison with 95% intervals</caption>
              <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="p-2 font-medium">Protocol</th>
                  <th className="p-2 font-medium">Metric</th>
                  <th className="p-2 font-medium">ML</th>
                  <th className="p-2 font-medium">Weighted baseline</th>
                  <th className="p-2 font-medium">Difference [95% CI]</th>
                </tr>
              </thead>
              <tbody>
                {PROTOCOLS.map((p) => {
                  const h = cv.protocols[p.key]?.headline[p.metric];
                  if (!h) return null;
                  const sig = h.difference.ci_low > 0 || h.difference.ci_high < 0;
                  return (
                    <tr key={p.key} className="border-t">
                      <td className="p-2">{p.label}</td>
                      <td className="p-2 font-mono text-xs">{p.metric}</td>
                      <td className="p-2 tabular-nums">{fmt(h.ml.mean)}</td>
                      <td className="p-2 tabular-nums">{fmt(h.weighted_baseline.mean)}</td>
                      <td className="p-2 tabular-nums">
                        <span className={sig ? "font-semibold" : ""}>
                          {signed(h.difference.mean_diff)}
                        </span>{" "}
                        <span className="text-xs text-muted-foreground">
                          [{signed(h.difference.ci_low)}, {signed(h.difference.ci_high)}]
                          {sig ? "" : " · no measurable difference"}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      <div className="space-y-3">
        <h3 className="text-sm font-semibold">All methods on the held-out test students</h3>
        <div role="tablist" aria-label="Evaluation protocol" className="flex flex-wrap gap-1.5">
          {PROTOCOLS.map((p) => (
            <Button
              key={p.key}
              type="button"
              role="tab"
              size="sm"
              aria-selected={p.key === current.key}
              variant={p.key === current.key ? "default" : "outline"}
              onClick={() => setProtocol(p.key)}
            >
              {p.label}
            </Button>
          ))}
        </div>
        <p className="text-xs text-muted-foreground">
          {current.help} Metric: <span className="font-mono">{current.metric}</span>, mean with 95%
          bootstrap interval.
        </p>
        <ul className="space-y-2" aria-label={`${current.label} results`}>
          {rows.map(({ name, cell }) => (
            <li
              key={name}
              className="grid grid-cols-[minmax(0,12rem)_1fr_auto] items-center gap-2 text-sm"
            >
              <span
                className={`truncate ${name === evaluation.selected_family ? "font-semibold" : ""}`}
                title={labels[name] ?? name}
              >
                {labels[name] ?? name}
                {name === evaluation.selected_family ? " (selected)" : ""}
              </span>
              <Bar value={cell.mean} max={best} muted={name in (evaluation.baselines ?? {})} />
              <span className="text-xs tabular-nums">
                {fmt(cell.mean)}{" "}
                <span className="text-muted-foreground">
                  [{fmt(cell.ci95[0])}, {fmt(cell.ci95[1])}]
                </span>
              </span>
            </li>
          ))}
        </ul>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">Feature-group importance</h3>
          <p className="text-xs text-muted-foreground">{evaluation.feature_importance?.method}</p>
          <ul className="space-y-1.5">
            {importance.map(([g, v]) => (
              <li
                key={g}
                className="grid grid-cols-[minmax(0,11rem)_1fr_auto] items-center gap-2 text-sm"
              >
                <span className="truncate">
                  {evaluation.feature_importance?.group_labels[g] ?? g}
                </span>
                <Bar value={Math.max(0, v.mean)} max={maxImp} />
                <span className="text-xs tabular-nums">{signed(v.mean)}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="space-y-2">
          <h3 className="text-sm font-semibold">
            Per-student results (test, NDCG@10 vs. baseline)
          </h3>
          {[
            { k: "Cold start", a: cold },
            { k: "Warm start", a: warm },
          ].map(({ k, a }) =>
            a?.by_archetype ? (
              <div key={k} className="text-sm">
                <p className="font-medium">
                  {k}: wins / ties / losses {a["ndcg@10_difference_per_student"]?.wins ?? 0} /{" "}
                  {a["ndcg@10_difference_per_student"]?.ties ?? 0} /{" "}
                  {a["ndcg@10_difference_per_student"]?.losses ?? 0}
                </p>
                <ul className="text-xs text-muted-foreground">
                  {Object.entries(a.by_archetype).map(([arch, v]) => (
                    <li key={arch}>
                      {arch.replace("_", " ")} ({v.students}):{" "}
                      {signed(v["mean_ndcg@10_difference"])}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null,
          )}
          <p className="text-xs text-muted-foreground">
            Archetypes are hidden simulator labels used only for analysis, never as model inputs.
          </p>
        </div>
      </div>

      <div className="space-y-2">
        <h3 className="text-sm font-semibold">Model selection (validation students)</h3>
        <div className="relative overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[520px] text-sm">
            <caption className="sr-only">Hyper-parameter trials</caption>
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th className="p-2 font-medium">Family</th>
                <th className="p-2 font-medium">Parameters</th>
                <th className="p-2 font-medium">Validation NDCG@10</th>
              </tr>
            </thead>
            <tbody>
              {(evaluation.trials ?? []).map((t, i) => (
                <tr key={i} className="border-t">
                  <td className="p-2 font-medium">
                    {labels[String(t.family)] ?? String(t.family)}
                  </td>
                  <td className="p-2">
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(t.params ?? {}).map(([k, v]) => (
                        <span
                          key={k}
                          className="inline-flex items-center rounded border bg-muted/50 px-1.5 py-0.5 text-xs text-foreground tabular-nums"
                        >
                          {k.replace(/_/g, " ")}: {String(v)}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="p-2 tabular-nums">{fmt(Number(t["validation_ndcg@10"]))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted-foreground">
          Baseline validation NDCG@10:{" "}
          {fmt(Number(evaluation.summary?.validation?.["weighted_baseline_ndcg@10"] ?? 0))}.
          Position-bias exponent estimated from exploration slots: η ={" "}
          {evaluation.summary?.position_propensity?.eta ?? "?"}. {PROTOCOL_LABEL.cold_start} and
          warm start use hidden simulator utility, which only exists for synthetic data.
        </p>
      </div>

      <details className="rounded-lg border p-3">
        <summary className="cursor-pointer text-sm font-medium">Full evaluation report</summary>
        <pre className="mt-2 max-h-96 overflow-auto text-xs whitespace-pre-wrap">
          {detail.report_markdown}
        </pre>
      </details>
    </section>
  );
}
