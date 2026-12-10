"use client";

import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { DemandDailyPoint } from "@/types/api";

const HEIGHT = 220;
const PAD = { top: 14, right: 64, bottom: 30, left: 44 };

function shortDate(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${Number(d)}/${Number(m)}`;
}

function niceTicks(lo: number, hi: number, count = 4): number[] {
  const span = Math.max(hi - lo, 1);
  const raw = span / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((f) => f * mag).find((s) => s >= raw) ?? raw;
  const start = Math.floor(lo / step) * step;
  const ticks: number[] = [];
  for (let v = start; v <= hi + step / 2; v += step) ticks.push(v);
  return ticks;
}

/**
 * Daily meals sold vs. the model's out-of-sample prediction over the hold-out period.
 * Identity is never colour alone: solid vs. dashed lines, a legend, end labels and a table.
 */
export function DemandChart({ points }: { points: DemandDailyPoint[] }) {
  const wrap = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    const el = wrap.current;
    // Older browsers (and jsdom) lack ResizeObserver: keep the default width.
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setWidth(Math.max(280, Math.round(entry.contentRect.width)));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const geo = useMemo(() => {
    const values = points.flatMap((p) => [p.actual, p.predicted]);
    const ticks = niceTicks(Math.min(...values), Math.max(...values));
    const lo = ticks[0] ?? 0;
    const hi = ticks[ticks.length - 1] ?? 1;
    const plotW = width - PAD.left - PAD.right;
    const plotH = HEIGHT - PAD.top - PAD.bottom;
    const x = (i: number) =>
      PAD.left + (points.length < 2 ? plotW / 2 : (i * plotW) / (points.length - 1));
    const y = (v: number) => PAD.top + plotH * (1 - (v - lo) / Math.max(hi - lo, 1));
    const path = (key: "actual" | "predicted") =>
      points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join("");
    const labelEvery = Math.max(1, Math.ceil(points.length / Math.max(2, Math.floor(plotW / 64))));
    return { ticks, x, y, path, plotW, labelEvery };
  }, [points, width]);

  if (points.length === 0) return null;
  const last = points[points.length - 1]!;
  const current = active !== null ? points[active] : undefined;

  function onMove(e: PointerEvent<SVGRectElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    const ratio = (e.clientX - box.left) / Math.max(box.width, 1);
    setActive(Math.max(0, Math.min(points.length - 1, Math.round(ratio * (points.length - 1)))));
  }

  function onKey(e: KeyboardEvent<SVGSVGElement>) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const step = e.key === "ArrowRight" ? 1 : -1;
    setActive((i) => Math.max(0, Math.min(points.length - 1, (i ?? points.length - 1) + step)));
  }

  // Keep the two end labels apart when the lines finish close together.
  let actualY = geo.y(last.actual);
  let forecastY = geo.y(last.predicted);
  if (Math.abs(actualY - forecastY) < 14) {
    const mid = (actualY + forecastY) / 2;
    const up = last.actual >= last.predicted;
    actualY = mid + (up ? -7 : 7);
    forecastY = mid + (up ? 7 : -7);
  }

  return (
    <div className="space-y-3">
      <ul
        className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted-foreground"
        aria-hidden="true"
      >
        <li className="flex items-center gap-2">
          <svg width="22" height="8">
            <line x1="0" x2="22" y1="4" y2="4" stroke="var(--chart-actual)" strokeWidth="2" />
          </svg>
          Meals sold
        </li>
        <li className="flex items-center gap-2">
          <svg width="22" height="8">
            <line
              x1="0"
              x2="22"
              y1="4"
              y2="4"
              stroke="var(--chart-forecast)"
              strokeWidth="2"
              strokeDasharray="5 3"
            />
          </svg>
          Model prediction (made without that day&rsquo;s sales)
        </li>
      </ul>
      <div ref={wrap} className="relative">
        <svg
          width={width}
          height={HEIGHT}
          viewBox={`0 0 ${width} ${HEIGHT}`}
          role="img"
          aria-label={`Meals sold and predicted per day, ${points[0]!.day} to ${last.day}. Use the arrow keys to read each day; the table below lists every value.`}
          tabIndex={0}
          onKeyDown={onKey}
          onBlur={() => setActive(null)}
          className="block max-w-full rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          {geo.ticks.map((t) => (
            <g key={t}>
              <line
                x1={PAD.left}
                x2={width - PAD.right}
                y1={geo.y(t)}
                y2={geo.y(t)}
                stroke="var(--border)"
                strokeWidth="1"
              />
              <text
                x={PAD.left - 8}
                y={geo.y(t) + 4}
                textAnchor="end"
                className="fill-muted-foreground text-[11px] tabular-nums"
              >
                {t}
              </text>
            </g>
          ))}
          {points.map((p, i) =>
            (points.length - 1 - i) % geo.labelEvery === 0 ? (
              <text
                key={p.day}
                x={geo.x(i)}
                y={HEIGHT - 8}
                textAnchor="middle"
                className="fill-muted-foreground text-[11px] tabular-nums"
              >
                {shortDate(p.day)}
              </text>
            ) : null,
          )}
          <path
            d={geo.path("predicted")}
            fill="none"
            stroke="var(--chart-forecast)"
            strokeWidth="2"
            strokeDasharray="5 3"
            strokeLinejoin="round"
          />
          <path
            d={geo.path("actual")}
            fill="none"
            stroke="var(--chart-actual)"
            strokeWidth="2"
            strokeLinejoin="round"
          />
          <text
            x={width - PAD.right + 6}
            y={actualY + 4}
            className="fill-foreground text-[11px] font-medium"
          >
            Sold
          </text>
          <text
            x={width - PAD.right + 6}
            y={forecastY + 4}
            className="fill-foreground text-[11px] font-medium"
          >
            Predicted
          </text>
          {current && active !== null ? (
            <g pointerEvents="none">
              <line
                x1={geo.x(active)}
                x2={geo.x(active)}
                y1={PAD.top}
                y2={HEIGHT - PAD.bottom}
                stroke="var(--muted-foreground)"
                strokeWidth="1"
              />
              <circle
                cx={geo.x(active)}
                cy={geo.y(current.actual)}
                r="4.5"
                fill="var(--chart-actual)"
                stroke="var(--card)"
                strokeWidth="2"
              />
              <circle
                cx={geo.x(active)}
                cy={geo.y(current.predicted)}
                r="4.5"
                fill="var(--chart-forecast)"
                stroke="var(--card)"
                strokeWidth="2"
              />
            </g>
          ) : null}
          <rect
            x={PAD.left}
            y={PAD.top}
            width={geo.plotW}
            height={HEIGHT - PAD.top - PAD.bottom}
            fill="transparent"
            onPointerMove={onMove}
            onPointerLeave={() => setActive(null)}
          />
        </svg>
        {current && active !== null ? (
          <div
            role="status"
            className="pointer-events-none absolute top-1 rounded-(--radius-surface) border bg-card px-2.5 py-1.5 text-xs shadow-sm"
            style={{
              left: Math.min(Math.max(geo.x(active) - 70, 0), width - 150),
            }}
          >
            <p className="font-medium">{current.day}</p>
            <p className="tabular-nums">Sold: {current.actual}</p>
            <p className="tabular-nums">Predicted: {Math.round(current.predicted)}</p>
          </div>
        ) : null}
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer font-medium text-teal underline-offset-4 hover:underline">
          Show the numbers as a table
        </summary>
        <div className="mt-2 max-h-72 overflow-auto rounded-lg border">
          <table className="w-full text-sm tabular-nums">
            <caption className="sr-only">Daily meals sold and predicted</caption>
            <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
              <tr>
                <th scope="col" className="p-2 font-medium">
                  Date
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Sold
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Predicted
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Same-weekday average
                </th>
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.day} className="border-t">
                  <th scope="row" className="p-2 text-left font-normal">
                    {p.day}
                  </th>
                  <td className="p-2 text-right">{p.actual}</td>
                  <td className="p-2 text-right">{Math.round(p.predicted)}</td>
                  <td className="p-2 text-right">
                    {p.baseline === null ? "—" : Math.round(p.baseline)}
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
