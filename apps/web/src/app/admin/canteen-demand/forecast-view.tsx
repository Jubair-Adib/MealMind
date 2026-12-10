"use client";

import { CalendarDays, FlaskConical, Info } from "lucide-react";
import { useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/services/api-client";
import { getForecast } from "@/services/canteen-demand";
import type { DemandForecast, DemandMetric, ForecastMethod } from "@/types/api";
import { DemandChart } from "./demand-chart";
import { MEAL_LABEL, formatDay } from "./labels";
import { Tile } from "./tile";

const METHOD: Record<ForecastMethod, { label: string; help: string }> = {
  model: {
    label: "Learned model",
    help: "Gradient-boosted model trained on this canteen's own history, with a 10–90% range.",
  },
  baseline: {
    label: "Same-weekday average",
    help: "Too little history for the model: average sales of the same weekday in recent weeks.",
  },
  insufficient_history: {
    label: "Not enough history",
    help: "Record a few days of sales to get a forecast.",
  },
};

const pct = (v: number | null, digits = 0) => (v === null ? "—" : `${(v * 100).toFixed(digits)}%`);
const num = (v: number | null, digits = 1) => (v === null ? "—" : v.toFixed(digits));

function MetricCard({
  title,
  metric,
  note,
}: {
  title: string;
  metric: DemandMetric;
  note?: string;
}) {
  return (
    <div className="rounded-(--radius-surface) border bg-card p-3">
      <p className="text-xs text-muted-foreground">{title}</p>
      <p className="mt-1 text-sm">
        <span className="font-semibold tabular-nums">{num(metric.mae)}</span> meals average error ·{" "}
        <span className="font-semibold tabular-nums">{pct(metric.wape, 1)}</span> of sales
      </p>
      {note ? <p className="mt-1 text-xs text-muted-foreground">{note}</p> : null}
    </div>
  );
}

export function ForecastView({ placeId }: { placeId: string }) {
  const [targetDate, setTargetDate] = useState("");
  const [shortage, setShortage] = useState("1.5");
  const [waste, setWaste] = useState("1");
  const [data, setData] = useState<DemandForecast | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [reload, setReload] = useState(0);

  const shortageCost = Number(shortage);
  const wasteCost = Number(waste);
  const costsValid = shortageCost > 0 && shortageCost <= 10 && wasteCost > 0 && wasteCost <= 10;

  useEffect(() => {
    if (!costsValid) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      setLoading(true);
      getForecast(
        placeId,
        { targetDate: targetDate || undefined, shortageCost, wasteCost },
        controller.signal,
      )
        .then((d) => {
          setData(d);
          setError(null);
        })
        .catch((e: unknown) => {
          if (controller.signal.aborted) return;
          setError(e instanceof ApiError ? e.message : "Could not load the forecast.");
        })
        .finally(() => !controller.signal.aborted && setLoading(false));
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [placeId, targetDate, shortageCost, wasteCost, costsValid, reload]);

  const percentile = costsValid
    ? Math.round((100 * shortageCost) / (shortageCost + wasteCost))
    : null;

  return (
    <div className="space-y-6">
      <section aria-labelledby="settings-heading" className="space-y-3 rounded-xl border p-4">
        <h2 id="settings-heading" className="sr-only">
          Forecast settings
        </h2>
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="space-y-1">
            <Label htmlFor="fc-date">Service day</Label>
            <Input
              id="fc-date"
              type="date"
              value={targetDate || data?.target_date || ""}
              onChange={(e) => setTargetDate(e.target.value)}
              className="h-10"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="fc-shortage">Cost of a student going without (per meal)</Label>
            <Input
              id="fc-shortage"
              type="number"
              inputMode="decimal"
              min={0.1}
              max={10}
              step={0.1}
              value={shortage}
              onChange={(e) => setShortage(e.target.value)}
              aria-invalid={!costsValid || undefined}
              className="h-10"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="fc-waste">Cost of a wasted meal</Label>
            <Input
              id="fc-waste"
              type="number"
              inputMode="decimal"
              min={0.1}
              max={10}
              step={0.1}
              value={waste}
              onChange={(e) => setWaste(e.target.value)}
              aria-invalid={!costsValid || undefined}
              className="h-10"
            />
          </div>
        </div>
        <p className="text-sm text-muted-foreground" aria-live="polite">
          {percentile === null
            ? "Enter both costs as numbers between 0.1 and 10."
            : `Preparation is set at the ${percentile}th percentile of expected demand: running out is weighted ${(shortageCost / wasteCost).toFixed(1)}× as heavily as waste.`}
        </p>
      </section>

      {error ? <ErrorState message={error} onRetry={() => setReload((n) => n + 1)} /> : null}
      {!data && !error ? (
        <div className="space-y-2">
          <p role="status" className="text-sm text-muted-foreground">
            Fitting the model to this canteen&rsquo;s history. The first forecast takes a few
            seconds.
          </p>
          <Skeleton className="h-96 w-full rounded-xl" />
        </div>
      ) : null}

      {data && !error ? (
        <div
          className={loading ? "space-y-6 opacity-60 transition-opacity" : "space-y-6"}
          aria-busy={loading}
        >
          {data.synthetic ? (
            <p
              className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm"
              data-testid="synthetic-demand-banner"
            >
              <FlaskConical className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <span>
                <span className="font-semibold">Synthetic demonstration data.</span> This canteen
                and its sales history are generated. Accuracy figures check that the pipeline works;
                they are not evidence about any real canteen.
              </span>
            </p>
          ) : null}

          <section aria-labelledby="summary-heading" className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="summary-heading" className="font-heading text-xl font-semibold">
                {formatDay(data.target_date)}
              </h2>
              <Badge variant="secondary" title={METHOD[data.method].help}>
                {METHOD[data.method].label}
              </Badge>
              {data.calendar.is_exam ? <Badge variant="outline">Exam period</Badge> : null}
              {data.calendar.is_holiday ? <Badge variant="outline">Holiday</Badge> : null}
              {data.calendar.is_event ? <Badge variant="outline">Campus event</Badge> : null}
              {data.calendar.note ? (
                <span className="flex items-center gap-1 text-sm text-muted-foreground">
                  <CalendarDays className="size-4" aria-hidden="true" />
                  {data.calendar.note}
                </span>
              ) : null}
            </div>
            <p className="text-sm text-muted-foreground">{METHOD[data.method].help}</p>

            {data.items.length > 0 ? (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Tile
                  label="Expected meals sold"
                  value={Math.round(data.totals.predicted).toString()}
                  unit="meals"
                />
                <Tile
                  label="Likely range (10–90%)"
                  value={
                    data.totals.range_low === null || data.totals.range_high === null
                      ? "—"
                      : `${data.totals.range_low}–${data.totals.range_high}`
                  }
                  hint={
                    data.method === "model" ? "Sum of the item ranges" : "Needs the learned model"
                  }
                />
                <Tile
                  label="Recommended to prepare"
                  value={data.totals.recommended_prep.toString()}
                  unit="portions"
                  emphasis
                />
                <Tile
                  label="Pre-orders received"
                  value={data.totals.pre_orders.toString()}
                  hint={
                    [
                      data.totals.student_plans > 0
                        ? `${data.totals.student_plans} planned by students in the app`
                        : null,
                      data.totals.actual_sold !== null
                        ? `Actually sold that day: ${data.totals.actual_sold}`
                        : null,
                    ]
                      .filter(Boolean)
                      .join(" · ") || undefined
                  }
                />
              </div>
            ) : (
              <EmptyState title="Nothing to forecast for this day">
                Record sales in the “Record a day” tab, then come back.
              </EmptyState>
            )}

            {data.notes.length > 0 ? (
              <ul className="space-y-1.5 rounded-lg border bg-accent/50 p-3 text-sm text-accent-foreground">
                {data.notes.map((note) => (
                  <li key={note} className="flex gap-2">
                    <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                    <span>{note}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>

          {data.meals.length > 0 ? (
            <section aria-labelledby="meals-heading" className="space-y-2">
              <h2 id="meals-heading" className="font-semibold">
                By meal
              </h2>
              <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                {data.meals.map((m) => (
                  <li key={m.meal_time} className="rounded-(--radius-surface) border bg-card p-3">
                    <p className="text-sm font-medium">{MEAL_LABEL[m.meal_time]}</p>
                    <p className="text-sm text-muted-foreground tabular-nums">
                      Prepare{" "}
                      <span className="font-semibold text-foreground">{m.recommended_prep}</span> ·
                      expect {Math.round(m.predicted)}
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {data.items.length > 0 ? (
            <section aria-labelledby="items-heading" className="space-y-2">
              <h2 id="items-heading" className="font-semibold">
                Item by item
              </h2>
              <div className="relative overflow-x-auto rounded-lg border">
                <table className="w-full min-w-[720px] text-sm">
                  <caption className="sr-only">
                    Forecast and recommended preparation for each item on {data.target_date}
                  </caption>
                  <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
                    <tr>
                      <th scope="col" className="p-2 font-medium">
                        Item
                      </th>
                      <th scope="col" className="p-2 text-right font-medium">
                        Prepare
                      </th>
                      <th scope="col" className="p-2 text-right font-medium">
                        Expected
                      </th>
                      <th scope="col" className="p-2 text-right font-medium">
                        Range
                      </th>
                      <th scope="col" className="p-2 text-right font-medium">
                        Pre-orders
                      </th>
                      <th scope="col" className="p-2 text-right font-medium">
                        Same day last week
                      </th>
                      {data.totals.actual_sold !== null ? (
                        <th scope="col" className="p-2 text-right font-medium">
                          Sold
                        </th>
                      ) : null}
                      <th scope="col" className="p-2 font-medium">
                        Price
                      </th>
                    </tr>
                  </thead>
                  <tbody className="tabular-nums">
                    {data.items.map((item) => (
                      <tr key={`${item.menu_item_id}-${item.meal_time}`} className="border-t">
                        <th scope="row" className="p-2 text-left font-normal">
                          <span className="font-medium">{item.item_name}</span>
                          <span className="block text-xs text-muted-foreground">
                            {MEAL_LABEL[item.meal_time]}
                          </span>
                        </th>
                        <td className="p-2 text-right text-base font-semibold">
                          {item.recommended_prep ?? "—"}
                        </td>
                        <td className="p-2 text-right">
                          {item.predicted === null ? "No history" : Math.round(item.predicted)}
                        </td>
                        <td className="p-2 text-right text-muted-foreground">
                          {item.range_low === null ? "—" : `${item.range_low}–${item.range_high}`}
                        </td>
                        <td className="p-2 text-right">
                          {item.pre_orders ?? "—"}
                          {item.student_plans ? (
                            <span className="block text-xs text-muted-foreground">
                              {item.student_plans} in app
                            </span>
                          ) : null}
                        </td>
                        <td className="p-2 text-right">{item.sold_same_day_last_week ?? "—"}</td>
                        {data.totals.actual_sold !== null ? (
                          <td className="p-2 text-right">{item.actual_sold ?? "—"}</td>
                        ) : null}
                        <td className="p-2">
                          <PriceTicket amount={item.price_bdt} className="text-sm" />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ) : null}

          {data.evaluation ? (
            <section aria-labelledby="check-heading" className="space-y-3 rounded-xl border p-4">
              <div>
                <h2 id="check-heading" className="font-semibold">
                  How well would it have done?
                </h2>
                <p className="text-sm text-muted-foreground">
                  Hold-out check: a model trained only on days up to{" "}
                  {formatDay(data.evaluation.train_through)} predicted the following{" "}
                  {data.evaluation.test_days} days, one item and meal at a time, and was compared
                  with what was actually sold.
                </p>
              </div>
              <div className="grid gap-2 sm:grid-cols-3">
                <MetricCard
                  title="Learned model"
                  metric={data.evaluation.model}
                  note={`Actual sales fell inside the 10–90% range ${pct(data.evaluation.model.range_coverage)} of the time.`}
                />
                <MetricCard
                  title="Same weekday, last 4 weeks"
                  metric={data.evaluation.baseline_same_weekday}
                />
                <MetricCard
                  title="Average of the last 7 days"
                  metric={data.evaluation.baseline_last_7_days}
                />
              </div>
              <h3 className="pt-2 text-sm font-semibold">
                Daily totals, last {data.evaluation.daily.length} days of the check
              </h3>
              <DemandChart points={data.evaluation.daily} />
              <p className="text-xs text-muted-foreground">
                Model {data.model_version} · trained on {data.training_rows.toLocaleString("en-GB")}{" "}
                item-days through {data.trained_through ? formatDay(data.trained_through) : "—"} ·
                sales are capped by what was prepared, so sold-out days understate demand.
              </p>
            </section>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
