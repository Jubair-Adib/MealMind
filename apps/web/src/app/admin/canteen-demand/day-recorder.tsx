"use client";

import { Save } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { FormError, SubmitButton } from "@/components/forms/fields";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/toast";
import { ApiError } from "@/services/api-client";
import { getDaySheet, saveDaySheet } from "@/services/canteen-demand";
import type { DayEntryInput, DaySheet, DaySheetRow } from "@/types/api";
import { MEAL_LABEL, formatDay, todayInDhaka } from "./labels";

interface RowState {
  prepared: string;
  sold: string;
  leftover: string;
  soldOut: boolean;
  preOrders: string;
}

const key = (r: Pick<DaySheetRow, "menu_item_id" | "meal_time">) =>
  `${r.menu_item_id}:${r.meal_time}`;
const text = (v: number | null) => (v === null ? "" : String(v));

function toState(row: DaySheetRow): RowState {
  return {
    prepared: text(row.prepared_qty),
    sold: text(row.sold_qty),
    leftover: text(row.leftover_qty),
    soldOut: row.sold_out,
    preOrders: text(row.pre_order_count),
  };
}

function parse(value: string): number | null {
  if (value.trim() === "") return null;
  const n = Number(value);
  return Number.isInteger(n) && n >= 0 ? n : Number.NaN;
}

/** Client-side check of one row (the API validates again and has the final say). */
export function rowProblem(state: RowState, canRecordSales: boolean): string | null {
  const prepared = parse(state.prepared);
  const sold = parse(state.sold);
  const leftover = parse(state.leftover);
  const pre = parse(state.preOrders);
  if ([prepared, sold, leftover, pre].some((v) => Number.isNaN(v))) {
    return "Use whole numbers of 0 or more.";
  }
  if (!canRecordSales) return null;
  if ((prepared === null) !== (sold === null)) return "Enter both prepared and sold.";
  if (prepared !== null && sold !== null) {
    if (sold > prepared) return "Sold cannot be more than prepared.";
    if (leftover !== null && leftover > prepared - sold) {
      return "Leftover cannot be more than prepared minus sold.";
    }
    if (state.soldOut && sold !== prepared) return "Sold out means sold equals prepared.";
  } else if (leftover !== null || state.soldOut) {
    return "Leftover and sold out need prepared and sold.";
  }
  return null;
}

function NumberCell({
  id,
  label,
  value,
  onChange,
  invalid,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  invalid: boolean;
}) {
  return (
    <td className="p-1.5">
      <Input
        id={id}
        aria-label={label}
        type="number"
        inputMode="numeric"
        min={0}
        step={1}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={invalid || undefined}
        className="h-10 w-20 text-right tabular-nums"
      />
    </td>
  );
}

export function DayRecorder({ placeId }: { placeId: string }) {
  const toast = useToast();
  const [day, setDay] = useState(todayInDhaka);
  const [sheet, setSheet] = useState<DaySheet | null>(null);
  const [rows, setRows] = useState<Record<string, RowState>>({});
  const [calendar, setCalendar] = useState({
    is_exam: false,
    is_holiday: false,
    is_event: false,
    note: "",
  });
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    if (!day) return;
    const controller = new AbortController();
    getDaySheet(placeId, day, controller.signal)
      .then((data) => {
        setSheet(data);
        setRows(Object.fromEntries(data.rows.map((r) => [key(r), toState(r)])));
        setCalendar({
          is_exam: data.calendar.is_exam,
          is_holiday: data.calendar.is_holiday,
          is_event: data.calendar.is_event,
          note: data.calendar.note ?? "",
        });
        setLoadError(null);
        setSaveError(null);
      })
      .catch((e: unknown) => {
        if (!controller.signal.aborted) {
          setLoadError(e instanceof ApiError ? e.message : "Could not load this day.");
        }
      });
    return () => controller.abort();
  }, [placeId, day, reload]);

  const problems = useMemo(() => {
    if (!sheet) return {};
    return Object.fromEntries(
      sheet.rows.map((r) => [
        key(r),
        rowProblem(rows[key(r)] ?? toState(r), sheet.can_record_sales),
      ]),
    );
  }, [rows, sheet]);
  const problemCount = Object.values(problems).filter(Boolean).length;

  function update(k: string, patch: Partial<RowState>) {
    setRows((current) => ({ ...current, [k]: { ...current[k]!, ...patch } }));
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!sheet || problemCount > 0) return;
    setSaving(true);
    setSaveError(null);
    const entries: DayEntryInput[] = sheet.rows.map((r) => {
      const s = rows[key(r)] ?? toState(r);
      const sales = sheet.can_record_sales;
      return {
        menu_item_id: r.menu_item_id,
        meal_time: r.meal_time,
        prepared_qty: sales ? parse(s.prepared) : null,
        sold_qty: sales ? parse(s.sold) : null,
        leftover_qty: sales ? parse(s.leftover) : null,
        sold_out: sales ? s.soldOut : false,
        pre_order_count: parse(s.preOrders),
      };
    });
    try {
      const saved = await saveDaySheet(placeId, sheet.day, {
        calendar: { ...calendar, note: calendar.note.trim() || null },
        entries,
      });
      setSheet(saved);
      setRows(Object.fromEntries(saved.rows.map((r) => [key(r), toState(r)])));
      toast.show({ tone: "success", message: `Saved ${formatDay(saved.day)}.` });
    } catch (err) {
      setSaveError(err instanceof ApiError ? err.message : "Could not save. Try again.");
    } finally {
      setSaving(false);
    }
  }

  const plannedInApp = sheet?.rows.reduce((n, r) => n + r.student_plans, 0) ?? 0;
  return (
    <form onSubmit={onSubmit} className="space-y-6" noValidate>
      <div className="flex flex-wrap items-end gap-4">
        <div className="space-y-1">
          <Label htmlFor="rec-day">Day</Label>
          <Input
            id="rec-day"
            type="date"
            value={day}
            onChange={(e) => setDay(e.target.value)}
            className="h-10 w-48"
          />
        </div>
        {sheet ? (
          <p className="pb-2 text-sm text-muted-foreground">
            {sheet.can_record_sales
              ? "Enter what was prepared and sold after service; pre-orders can be entered ahead."
              : "A future day: only pre-orders can be recorded."}{" "}
            Enter only pre-orders collected outside the app; students&rsquo; plans in the app are
            added automatically
            {plannedInApp > 0 ? ` (${plannedInApp} for this day)` : ""}.
          </p>
        ) : null}
      </div>

      {loadError ? (
        <ErrorState message={loadError} onRetry={() => setReload((n) => n + 1)} />
      ) : null}
      {!sheet && !loadError ? <Skeleton className="h-80 w-full rounded-xl" /> : null}

      {sheet && !loadError ? (
        <>
          <fieldset className="space-y-3 rounded-xl border p-4">
            <legend className="px-1 text-sm font-semibold">Academic calendar for this day</legend>
            <div className="flex flex-wrap gap-x-6 gap-y-2">
              {(
                [
                  ["is_exam", "Exam period"],
                  ["is_holiday", "University holiday"],
                  ["is_event", "Special campus event"],
                ] as const
              ).map(([field, label]) => (
                <label key={field} className="flex min-h-10 items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={calendar[field]}
                    onChange={(e) => setCalendar((c) => ({ ...c, [field]: e.target.checked }))}
                    className="size-5 accent-primary"
                  />
                  {label}
                </label>
              ))}
            </div>
            <div className="max-w-md space-y-1">
              <Label htmlFor="rec-note">Note (optional)</Label>
              <Input
                id="rec-note"
                value={calendar.note}
                maxLength={160}
                onChange={(e) => setCalendar((c) => ({ ...c, note: e.target.value }))}
                placeholder="e.g. Midterm week, Pohela Boishakh"
                className="h-10"
              />
            </div>
            <p className="text-xs text-muted-foreground">
              Days without any flag are treated as regular class days.
            </p>
          </fieldset>

          {sheet.rows.length === 0 ? (
            <EmptyState title="No menu items">
              Add menu items to this place under “Places and menus” first.
            </EmptyState>
          ) : (
            <div className="relative overflow-x-auto rounded-lg border">
              <table className="w-full min-w-[720px] text-sm">
                <caption className="sr-only">Sales and pre-orders for {sheet.day}</caption>
                <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
                  <tr>
                    <th scope="col" className="p-2 font-medium">
                      Item
                    </th>
                    {sheet.can_record_sales ? (
                      <>
                        <th scope="col" className="p-2 font-medium">
                          Prepared
                        </th>
                        <th scope="col" className="p-2 font-medium">
                          Sold
                        </th>
                        <th scope="col" className="p-2 font-medium">
                          Leftover
                        </th>
                        <th scope="col" className="p-2 font-medium">
                          Sold out
                        </th>
                      </>
                    ) : null}
                    <th scope="col" className="p-2 font-medium">
                      Pre-orders
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {sheet.rows.map((r) => {
                    const k = key(r);
                    const s = rows[k] ?? toState(r);
                    const problem = problems[k];
                    const id = `row-${k}`;
                    const name = `${r.item_name}, ${MEAL_LABEL[r.meal_time]}`;
                    return (
                      <tr key={k} className="border-t align-top">
                        <th scope="row" className="p-2 text-left font-normal">
                          <span className="font-medium">{r.item_name}</span>
                          <span className="block text-xs text-muted-foreground">
                            {MEAL_LABEL[r.meal_time]}
                            {r.is_available ? "" : " · no longer available"}
                          </span>
                          {problem ? (
                            <span role="alert" className="mt-1 block text-xs text-destructive">
                              {problem}
                            </span>
                          ) : null}
                        </th>
                        {sheet.can_record_sales ? (
                          <>
                            <NumberCell
                              id={`${id}-prepared`}
                              label={`${name}: prepared`}
                              value={s.prepared}
                              onChange={(v) => update(k, { prepared: v })}
                              invalid={Boolean(problem)}
                            />
                            <NumberCell
                              id={`${id}-sold`}
                              label={`${name}: sold`}
                              value={s.sold}
                              onChange={(v) =>
                                update(k, {
                                  sold: v,
                                  // Keep "sold out" honest when the numbers change.
                                  soldOut: s.soldOut && v === s.prepared,
                                })
                              }
                              invalid={Boolean(problem)}
                            />
                            <NumberCell
                              id={`${id}-leftover`}
                              label={`${name}: leftover`}
                              value={s.leftover}
                              onChange={(v) => update(k, { leftover: v })}
                              invalid={Boolean(problem)}
                            />
                            <td className="p-1.5">
                              <label className="relative flex h-10 items-center gap-2">
                                <input
                                  type="checkbox"
                                  checked={s.soldOut}
                                  onChange={(e) =>
                                    update(k, {
                                      soldOut: e.target.checked,
                                      ...(e.target.checked && s.prepared
                                        ? { sold: s.prepared, leftover: "0" }
                                        : {}),
                                    })
                                  }
                                  className="size-5 accent-primary"
                                />
                                <span className="sr-only">{`${name}: sold out`}</span>
                              </label>
                            </td>
                          </>
                        ) : null}
                        <NumberCell
                          id={`${id}-pre`}
                          label={`${name}: pre-orders`}
                          value={s.preOrders}
                          onChange={(v) => update(k, { preOrders: v })}
                          invalid={Boolean(problem)}
                        />
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          <FormError message={saveError} />
          <div className="flex flex-wrap items-center gap-3">
            <SubmitButton
              pending={saving}
              pendingLabel="Saving…"
              disabled={saving || problemCount > 0}
            >
              <Save aria-hidden="true" /> Save {formatDay(sheet.day)}
            </SubmitButton>
            <p className="text-sm text-muted-foreground" aria-live="polite">
              {problemCount > 0
                ? `${problemCount} ${problemCount === 1 ? "row needs" : "rows need"} fixing before saving.`
                : "Empty rows are left blank (or cleared if they had values)."}
            </p>
          </div>
        </>
      ) : null}
    </form>
  );
}
