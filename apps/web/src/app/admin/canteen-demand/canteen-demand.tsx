"use client";

import { ChartLine, ClipboardPen, LayoutDashboard } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { SelectField } from "@/components/forms/fields";
import { useAuth } from "@/hooks/use-auth";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api-client";
import { listDemandPlaces } from "@/services/canteen-demand";
import type { DemandPlace } from "@/types/api";
import { DashboardView } from "./dashboard-view";
import { DayRecorder } from "./day-recorder";
import { ForecastView } from "./forecast-view";
import { formatDay } from "./labels";
import { ManagersPanel } from "./managers-panel";

type Tab = "dashboard" | "forecast" | "record";
const TABS: { id: Tab; label: string; icon: typeof ChartLine }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "forecast", label: "Forecast", icon: ChartLine },
  { id: "record", label: "Record a day", icon: ClipboardPen },
];

export function CanteenDemand() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [places, setPlaces] = useState<DemandPlace[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  const { me } = useAuth();
  const isAdmin = me?.user.role === "admin";
  const requestedTab = params.get("tab");
  const tab: Tab = TABS.some((t) => t.id === requestedTab) ? (requestedTab as Tab) : "dashboard";
  const requested = params.get("place");
  const placeId = places?.some((p) => p.id === requested) ? requested : (places?.[0]?.id ?? null);
  const place = places?.find((p) => p.id === placeId) ?? null;

  useEffect(() => {
    const controller = new AbortController();
    listDemandPlaces(controller.signal)
      .then((data) => {
        setPlaces(data);
        setError(null);
      })
      .catch((e: unknown) => {
        if (!controller.signal.aborted) {
          setError(e instanceof ApiError ? e.message : "Could not load canteens.");
        }
      });
    return () => controller.abort();
  }, [reload]);

  function navigate(next: { place?: string; tab?: Tab }) {
    const search = new URLSearchParams(params.toString());
    if (next.place) search.set("place", next.place);
    if (next.tab) search.set("tab", next.tab);
    router.replace(`${pathname}?${search.toString()}`, { scroll: false });
  }

  if (error) return <ErrorState message={error} onRetry={() => setReload((n) => n + 1)} />;
  if (!places) return <Skeleton className="h-96 w-full rounded-xl" />;
  if (places.length === 0 || !place) {
    return isAdmin ? (
      <EmptyState title="No canteens yet">
        Add a place in the “Canteen” or “Hall dining” category under “Places and menus”, then record
        its daily sales here.
      </EmptyState>
    ) : (
      <EmptyState title="No canteen assigned to you yet">
        Ask a MealMind administrator to add you as the manager of your canteen.
      </EmptyState>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-[minmax(0,22rem)_1fr] sm:items-end">
        <SelectField
          id="demand-place"
          label="Canteen"
          value={place.id}
          onChange={(e) => navigate({ place: e.target.value })}
          options={places.map((p) => ({
            value: p.id,
            label: `${p.name} (${p.category_name}${p.is_synthetic ? ", synthetic" : ""})`,
          }))}
        />
        <p className="text-sm text-muted-foreground sm:pb-2.5">
          {place.recorded_days > 0 && place.first_sales_date && place.latest_sales_date
            ? `${place.recorded_days} ${place.recorded_days === 1 ? "day" : "days"} of sales recorded, ${formatDay(place.first_sales_date)} to ${formatDay(place.latest_sales_date)}.`
            : "No sales recorded yet."}
        </p>
      </div>

      {isAdmin ? <ManagersPanel key={place.id} placeId={place.id} placeName={place.name} /> : null}

      <div
        role="tablist"
        aria-label="Canteen demand views"
        className="relative flex gap-1 overflow-x-auto border-b"
      >
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`panel-${id}`}
            onClick={() => navigate({ tab: id })}
            className={cn(
              "-mb-px flex h-11 shrink-0 items-center gap-2 border-b-2 px-3 text-sm font-medium whitespace-nowrap transition-colors",
              tab === id
                ? "border-primary text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            <Icon className="size-4" aria-hidden="true" />
            {label}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "dashboard" ? (
          <DashboardView key={place.id} placeId={place.id} />
        ) : tab === "forecast" ? (
          <ForecastView key={place.id} placeId={place.id} />
        ) : (
          <DayRecorder key={place.id} placeId={place.id} />
        )}
      </div>
    </div>
  );
}
