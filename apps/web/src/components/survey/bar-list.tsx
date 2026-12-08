/**
 * Single-series horizontal bars for survey results. The value is always printed as text (the
 * bar is decoration, hidden from assistive tech), so nothing depends on colour or bar length.
 */
export interface BarItem {
  label: string;
  /** Bar length relative to `max`. */
  value: number;
  /** Text shown after the bar, e.g. "62% (32)". */
  display: string;
  /** Extra detail for the hover title, e.g. a confidence interval. */
  detail?: string;
}

export function BarList({
  items,
  max,
  label,
}: {
  items: BarItem[];
  max: number;
  /** Accessible name for the list. */
  label: string;
}) {
  return (
    <ul aria-label={label} className="space-y-2.5">
      {items.map((item) => (
        <li
          key={item.label}
          title={item.detail ? `${item.label}: ${item.display} · ${item.detail}` : undefined}
          className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 sm:grid-cols-[12rem_minmax(0,1fr)_6.5rem]"
        >
          <span className="col-span-2 text-sm leading-snug sm:col-span-1">{item.label}</span>
          <span aria-hidden="true" className="h-2.5 rounded-full bg-muted">
            <span
              className="block h-full rounded-full bg-teal"
              style={{ width: `${Math.max(2, Math.min(100, (item.value / max) * 100))}%` }}
            />
          </span>
          <span className="text-right text-sm font-medium tabular-nums">{item.display}</span>
        </li>
      ))}
    </ul>
  );
}
