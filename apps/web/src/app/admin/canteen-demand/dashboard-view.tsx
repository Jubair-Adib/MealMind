"use client";

import { FlaskConical } from "lucide-react";
import { useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/services/api-client";
import { getDashboard } from "@/services/canteen-demand";
import type { CanteenDashboard, DashboardItem } from "@/types/api";
import { formatDay, todayInDhaka } from "./labels";
import { Tile } from "./tile";

function change(now: number, before: number | null): string | undefined {
  if (before === null) return undefined;
  const diff = now - before;
  if (diff === 0) return `Same as the same day last week (${before})`;
  return `${diff > 0 ? "+" : "−"}${Math.abs(diff)} vs the same day last week (${before})`;
}

/**
 * Meals sold per item, largest first. Bars are direct-labelled with their value, so the number
 * never depends on reading the bar length; the table below adds prepared, leftover and revenue.
 */
export function SalesByFood({ items }: { items: DashboardItem[] }) {
  const max = Math.max(1, ...items.map((i) => i.sold));
  return (
    <div className="space-y-3">
      <ul className="space-y-2" aria-label="Meals sold per item">
        {items.map((item) => (
          <li
            key={item.menu_item_id}
            className="grid grid-cols-[minmax(6rem,11rem)_1fr] items-center gap-3 text-sm"
          >
            <span className="truncate" title={item.item_name}>
              {item.item_name}
            </span>
            <span className="flex items-center gap-2">
              <span
                className="h-5 rounded-r-[4px] bg-(--chart-actual)"
                style={{ width: `${Math.max((item.sold / max) * 100, 0.5)}%` }}
                aria-hidden="true"
              />
              <span className="shrink-0 font-medium tabular-nums">
                {item.sold}
                <span className="sr-only"> sold</span>
                {item.sold_out ? (
                  <span className="ml-1.5 text-xs font-normal text-muted-foreground">sold out</span>
                ) : null}
              </span>
            </span>
          </li>
        ))}
      </ul>
      <details className="text-sm">
        <summary className="cursor-pointer font-medium text-teal underline-offset-4 hover:underline">
          Show prepared, leftover and revenue per item
        </summary>
        <div className="relative mt-2 overflow-x-auto rounded-lg border">
          <table className="w-full text-sm tabular-nums">
            <caption className="sr-only">Sales per item</caption>
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th scope="col" className="p-2 font-medium">
                  Item
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Prepared
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Sold
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Leftover
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Revenue (Tk)
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.menu_item_id} className="border-t">
                  <th scope="row" className="p-2 text-left font-normal">
                    {i.item_name}
                  </th>
                  <td className="p-2 text-right">{i.prepared}</td>
                  <td className="p-2 text-right">{i.sold}</td>
                  <td className="p-2 text-right">{i.leftover ?? "—"}</td>
                  <td className="p-2 text-right">
                    {i.revenue_bdt === null ? "—" : i.revenue_bdt.toLocaleString("en-IN")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}

export function DashboardView({ placeId }: { placeId: string }) {
  const [day, setDay] = useState("");
  const [data, setData] = useState<CanteenDashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getDashboard(placeId, day || undefined, controller.signal)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e: unknown) => {
        if (!controller.signal.aborted) {
          setError(e instanceof ApiError ? e.message : "Could not load the dashboard.");
        }
      });
    return () => controller.abort();
  }, [placeId, day, reload]);

  if (error) return <ErrorState message={error} onRetry={() => setReload((n) => n + 1)} />;
  if (!data) return <Skeleton className="h-96 w-full rounded-xl" />;

  const shown = data.day;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-4">
        <div className="space-y-1.5">
          <Label htmlFor="dashboard-day">Day</Label>
          <Input
            id="dashboard-day"
            type="date"
            value={day || shown}
            max={todayInDhaka()}
            onChange={(e) => setDay(e.target.value)}
            className="h-10 w-48"
          />
        </div>
        <p className="pb-2.5 text-sm text-muted-foreground">
          {formatDay(shown)}
          {data.is_today ? " (today)" : !day && data.has_records ? " (latest recorded day)" : ""}
        </p>
      </div>

      {data.synthetic ? (
        <p className="flex items-start gap-2 rounded-lg border border-ticket/40 bg-ticket/10 p-3 text-sm">
          <FlaskConical className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>
            <strong>Synthetic data.</strong> This canteen and its sales are generated for
            development and demonstration; they describe no real canteen.
          </span>
        </p>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2">
        <Tile
          label="Meals sold"
          value={data.meals_sold.toLocaleString("en-IN")}
          hint={change(data.meals_sold, data.sold_same_day_last_week)}
        />
        <Tile
          label="Estimated revenue"
          value={<PriceTicket amount={data.revenue_bdt} className="text-2xl" />}
          hint={
            data.revenue_unpriced_items > 0
              ? `Meals sold × price. ${data.revenue_unpriced_items} item(s) without a price are left out.`
              : "Meals sold × price charged."
          }
        />
        <Tile
          label="Leftover meals"
          value={data.leftover === null ? "—" : data.leftover.toLocaleString("en-IN")}
          hint={
            data.leftover_unrecorded > 0
              ? `${data.leftover_unrecorded} item row(s) have no leftover recorded.`
              : `Prepared ${data.meals_prepared.toLocaleString("en-IN")} in total.`
          }
        />
        <Tile
          label="Student rating"
          value={data.rating_average === null ? "—" : `${data.rating_average.toFixed(1)}/5`}
          hint={
            data.rating_count > 0
              ? `Average of ${data.rating_count} published review${data.rating_count === 1 ? "" : "s"} (all time).`
              : "No published reviews yet."
          }
        />
      </div>

      <p className="text-sm text-muted-foreground">
        {data.student_plans_next_day > 0
          ? `${data.student_plans_next_day} student${data.student_plans_next_day === 1 ? " has" : "s have"} planned a meal here for ${formatDay(addDay(shown))}.`
          : `No student meal plans yet for ${formatDay(addDay(shown))}.`}
      </p>

      <section aria-labelledby="sales-by-food" className="space-y-3">
        <h2 id="sales-by-food" className="text-lg font-semibold">
          Sales by food
        </h2>
        {data.has_records ? (
          <SalesByFood items={data.items} />
        ) : (
          <EmptyState title="No sales recorded for this day">
            Record the day&rsquo;s numbers in the &ldquo;Record a day&rdquo; tab.
          </EmptyState>
        )}
      </section>
    </div>
  );
}

function addDay(iso: string): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}
