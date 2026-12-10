import type { ReactNode } from "react";

export function PageShell({
  title,
  description,
  children,
  width = "narrow",
}: {
  title: string;
  description?: ReactNode;
  children: ReactNode;
  width?: "narrow" | "wide";
}) {
  return (
    <div
      className={`mx-auto w-full ${width === "narrow" ? "max-w-md" : "max-w-4xl"} flex-1 px-4 py-8 sm:py-12`}
    >
      <div className="space-y-1.5">
        <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">{title}</h1>
        {description ? (
          <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
            {description}
          </p>
        ) : null}
      </div>
      <div className="mt-6 space-y-6">{children}</div>
    </div>
  );
}
