import { cn } from "@/lib/utils";

/**
 * MealMind chef-hat emblem: deep forest green badge with a warm tangerine chef hat.
 * Decorative: the parent link or heading carries the accessible label.
 */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={cn("size-9 shrink-0", className)} aria-hidden="true">
      <rect width="48" height="48" rx="12" fill="#0d3b31" />
      <path
        d="M15.5 23.5c-3 0-5.5-2.3-5.5-5.3 0-2.7 2-5 4.7-5.3C16.1 9.8 19.7 8 24 8s7.9 1.8 9.3 4.9c2.7.3 4.7 2.6 4.7 5.3 0 3-2.5 5.3-5.5 5.3H31v6.2c0 1-.8 1.8-1.8 1.8H18.8c-1 0-1.8-.8-1.8-1.8v-6.2h-1.5Z"
        fill="#ffe8cc"
        stroke="#ea6c00"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <rect x="17" y="28.5" width="14" height="3.2" rx="1.6" fill="#ea6c00" />
      <path
        d="M13 37.5c3.4 2.3 7.2 3.3 11 3.3s7.6-1 11-3.3"
        stroke="#ffe8cc"
        strokeWidth="2.4"
        strokeLinecap="round"
        fill="none"
      />
    </svg>
  );
}

/** Two-tone MealMind wordmark matching the uploaded brand logo (deep green + orange with chef hat). */
export function Wordmark({
  className,
  inverted = false,
}: {
  className?: string;
  inverted?: boolean;
}) {
  return (
    <span
      className={cn(
        "relative inline-flex items-baseline font-display text-xl leading-none font-extrabold tracking-tight select-none",
        className,
      )}
    >
      <span className={inverted ? "text-white" : "text-[#0d3b31] dark:text-[#ecfdf5]"}>Meal</span>
      <span className="relative text-[#ea6c00] dark:text-[#ff9b3d]">
        M
        <span className="relative inline-block">
          i
          <svg
            viewBox="0 0 24 20"
            className="pointer-events-none absolute -top-2.5 left-1/2 size-4 -translate-x-1/2"
            aria-hidden="true"
          >
            <path
              d="M5 12c-2 0-3.5-1.5-3.5-3.4 0-1.7 1.2-3.1 2.9-3.4C5.4 3 8 1.5 12 1.5s6.6 1.5 7.6 3.7c1.7.3 2.9 1.7 2.9 3.4 0 1.9-1.5 3.4-3.5 3.4h-1v4.2c0 .7-.5 1.3-1.2 1.3H7.2c-.7 0-1.2-.6-1.2-1.3V12H5Z"
              fill="#ffe4c4"
              stroke="#5a2800"
              strokeWidth="1.6"
              strokeLinejoin="round"
            />
            <rect x="6" y="14.5" width="12" height="2.4" rx="1.2" fill="#ea6c00" />
          </svg>
        </span>
        nd
      </span>
    </span>
  );
}

export function BrandLockup({
  className,
  inverted = false,
}: {
  className?: string;
  inverted?: boolean;
}) {
  return (
    <div className={cn("inline-flex flex-col items-start", className)}>
      <Wordmark className="text-3xl sm:text-4xl" inverted={inverted} />
      <p
        className={cn(
          "mt-1 text-xs font-semibold tracking-wide",
          inverted ? "text-white/80" : "text-[#0d3b31]/80 dark:text-[#c9e6dc]",
        )}
      >
        Smart Food Choices. Smarter Canteens.
      </p>
    </div>
  );
}
