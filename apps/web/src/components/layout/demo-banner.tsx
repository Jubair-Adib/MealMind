"use client";

import { FlaskConical } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { getDeployment } from "@/services/reviews";

/**
 * Subtle application-wide indicator shown only when the API runs in demo mode. Demo mode is
 * decided by the server (and impossible in production), never by the browser.
 */
export function DemoBanner() {
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    let cancelled = false;
    getDeployment()
      .then((d) => !cancelled && setDemo(d.demo_mode))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);
  if (!demo) return null;
  return (
    <div
      role="note"
      aria-label="Synthetic demonstration data"
      className="border-b border-ticket/60 bg-[color-mix(in_srgb,var(--ticket),white_78%)] text-ink"
      data-testid="demo-banner"
    >
      <p className="mx-auto flex w-full max-w-6xl items-center gap-2 px-4 py-1.5 text-xs">
        <FlaskConical className="size-3.5 shrink-0" aria-hidden="true" />
        <span>
          <strong className="font-medium">Synthetic demonstration data.</strong> Places, students,
          menus and reviews are fictional; DU halls and neighbourhoods are real reference points.
        </span>
        <Link
          href="/about/data"
          className="ml-auto shrink-0 font-semibold underline underline-offset-4"
        >
          Learn more
        </Link>
      </p>
    </div>
  );
}
