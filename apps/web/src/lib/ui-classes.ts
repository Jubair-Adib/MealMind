/**
 * Shared class strings for native form controls, so every select, text field and textarea has
 * the same height, radius, border, hover and focus treatment (docs/DESIGN_SYSTEM.md §2).
 */
export const controlClass =
  "h-11 w-full rounded-(--radius-control) border border-input bg-card px-3.5 text-base text-foreground outline-none transition-[border-color,box-shadow] duration-150 hover:border-foreground/40 focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30 aria-invalid:border-destructive aria-invalid:ring-destructive/20 disabled:cursor-not-allowed disabled:opacity-60 md:text-[0.95rem]";

/** A compact control for toolbars (sort menus, filters in a row). */
export const compactControlClass =
  "h-10 rounded-(--radius-control) border border-input bg-card px-3 text-sm text-foreground outline-none transition-[border-color,box-shadow] duration-150 hover:border-foreground/40 focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/30";
