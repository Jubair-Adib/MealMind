import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

const WIDTHS = {
  narrow: "max-w-md",
  wide: "max-w-(--container)",
  full: "max-w-(--container)",
} as const;

/** The one page header used everywhere: title, a readable description, optional actions. */
export function PageHeader({
  title,
  description,
  actions,
  className,
  titleId,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
  titleId?: string;
}) {
  return (
    <header className={cn("flex flex-wrap items-end justify-between gap-x-6 gap-y-4", className)}>
      <div className="max-w-2xl min-w-0 space-y-2.5">
        <h1 id={titleId} className="text-page-title">
          {title}
        </h1>
        {description ? (
          <div className="text-[1.0625rem] leading-relaxed text-muted-foreground">
            {description}
          </div>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  );
}

export function PageShell({
  title,
  description,
  actions,
  children,
  width = "narrow",
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  width?: keyof typeof WIDTHS;
}) {
  return (
    <div className={cn("mx-auto w-full flex-1 px-4 pt-8 pb-16 sm:pt-12", WIDTHS[width])}>
      <PageHeader title={title} description={description} actions={actions} />
      <div className="mt-8 space-y-6">{children}</div>
    </div>
  );
}
