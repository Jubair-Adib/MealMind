import {
  ChefHat,
  Coffee,
  CupSoda,
  Landmark,
  Store,
  UtensilsCrossed,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * Small coloured mark per kind of place, so a list can be scanned by type without photos
 * (MealMind has no per-place photos and never fakes them). Decorative: the type is also text.
 */
const MARKS: Record<string, { icon: LucideIcon; className: string }> = {
  canteen: { icon: UtensilsCrossed, className: "bg-[#e3f1f3] text-[#0a4f5b]" },
  "hall-dining": { icon: Landmark, className: "bg-[#e6e7f3] text-[#22264b]" },
  restaurant: { icon: ChefHat, className: "bg-[#fbe4e6] text-[#8f1c2a]" },
  cafe: { icon: Coffee, className: "bg-[#f3ebe0] text-[#6b4423]" },
  "tong-shop": { icon: CupSoda, className: "bg-[#fdf0cc] text-[#6e4f00]" },
  "street-food": { icon: Store, className: "bg-[#e2f2e8] text-[#1f5c38]" },
};

export function CategoryMark({ slug, className }: { slug: string; className?: string }) {
  const mark = MARKS[slug] ?? {
    icon: UtensilsCrossed,
    className: "bg-muted text-muted-foreground",
  };
  const Icon = mark.icon;
  return (
    <span
      className={cn(
        "flex size-11 shrink-0 items-center justify-center rounded-md",
        mark.className,
        className,
      )}
      aria-hidden="true"
    >
      <Icon className="size-5" />
    </span>
  );
}
