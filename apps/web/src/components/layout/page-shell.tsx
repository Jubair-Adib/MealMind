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
      className={`mx-auto w-full ${width === "narrow" ? "max-w-md" : "max-w-3xl"} flex-1 px-4 py-8 sm:py-12`}
    >
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      {description ? <p className="mt-2 text-sm text-muted-foreground">{description}</p> : null}
      <div className="mt-6 space-y-6">{children}</div>
    </div>
  );
}
