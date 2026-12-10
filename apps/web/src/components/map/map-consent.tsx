"use client";

import { Map as MapIcon } from "lucide-react";
import type { ReactNode } from "react";
import { useLocation } from "@/components/location/location-provider";
import { Button } from "@/components/ui/button";

/** Third-party disclosure before any map tile is requested. */
export function MapConsent({ children }: { children: ReactNode }) {
  const { mapConsent, setMapConsent } = useLocation();
  if (mapConsent) return <>{children}</>;
  return (
    <div className="flex flex-col items-start gap-3 rounded-(--radius-surface) border border-dashed p-4 text-sm">
      <p className="flex items-center gap-2 font-medium">
        <MapIcon className="size-4" aria-hidden="true" /> Map is off
      </p>
      <p className="text-muted-foreground">
        The map loads background images from OpenStreetMap&apos;s tile servers. They receive your IP
        address and the part of the map you view — not your account or your chosen location.
      </p>
      <Button type="button" variant="outline" className="h-10" onClick={() => setMapConsent(true)}>
        Show map
      </Button>
    </div>
  );
}
