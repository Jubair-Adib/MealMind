import type { Metadata } from "next";
import { Suspense } from "react";
import { PageShell } from "@/components/layout/page-shell";
import { CampusPicks } from "./campus-picks";

export const metadata: Metadata = { title: "Campus picks" };

export default function CampusPage() {
  return (
    <PageShell
      title="Campus picks"
      description="Places popular with your department and hall, trending near you, and hidden gems near your department — always within your budget and walking limit."
      width="wide"
    >
      <Suspense>
        <CampusPicks />
      </Suspense>
    </PageShell>
  );
}
