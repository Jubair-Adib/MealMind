import { cn } from "@/lib/utils";

/**
 * MealMind mark: a turmeric price ticket carrying the taka sign, on ink, with a rickshaw-red
 * stripe — budget-first food discovery in one glyph. Decorative: the parent link is labelled.
 */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={cn("size-8 shrink-0", className)} aria-hidden="true">
      <rect width="48" height="48" rx="11" fill="#22264b" />
      <path d="M17 12h20a3 3 0 0 1 3 3v18a3 3 0 0 1-3 3H17l-9-12z" fill="#f2b21b" />
      <circle cx="15.5" cy="24" r="2.2" fill="#22264b" />
      <text
        x="29"
        y="31.5"
        textAnchor="middle"
        fontFamily="'Baloo Da 2', 'Hind Siliguri', sans-serif"
        fontWeight="800"
        fontSize="22"
        fill="#22264b"
      >
        ৳
      </text>
      <rect x="8" y="40" width="32" height="3" rx="1.5" fill="#c8283a" />
    </svg>
  );
}

export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("font-display text-xl leading-none font-bold tracking-tight", className)}>
      MealMind
    </span>
  );
}
