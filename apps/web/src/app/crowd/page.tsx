import type { Metadata } from "next";
import { PageShell } from "@/components/layout/page-shell";
import { CrowdMonitor } from "./crowd-monitor";

export const metadata: Metadata = { title: "Campus crowd monitor" };

export default function CrowdPage() {
  return (
    <PageShell
      title="Campus crowd monitor"
      description="Where is it quiet right now? Live crowd and estimated waiting time from canteen staff and student reports in the last 30 minutes."
      width="wide"
    >
      <CrowdMonitor />
    </PageShell>
  );
}
