import { cn } from "@/lib/utils";

/** The price ticket (docs/DESIGN_SYSTEM.md §3): turmeric tag for whole-taka amounts. */
export function PriceTicket({
  amount,
  prefix,
  className,
  muted = false,
  label,
}: {
  amount: number | null;
  prefix?: string;
  className?: string;
  muted?: boolean;
  label?: string;
}) {
  if (amount === null) {
    return (
      <span className={cn("ticket ticket-muted text-sm", className)} aria-label="Price not known">
        Tk ?
      </span>
    );
  }
  return (
    <span
      className={cn("ticket text-base", muted && "ticket-muted", className)}
      aria-label={label ?? `${prefix ? `${prefix} ` : ""}Tk ${amount}`}
    >
      {prefix ? <span className="text-[0.68em] font-semibold">{prefix}</span> : null}
      <span className="text-[0.72em] font-semibold">Tk</span>
      <span className="tabular-nums">{amount.toLocaleString("en-IN")}</span>
    </span>
  );
}
