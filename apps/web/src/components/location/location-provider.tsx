"use client";

import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import type { Origin } from "@/lib/location";

interface LocationContextValue {
  origin: Origin | null;
  setOrigin: (origin: Origin | null) => void;
  /** User agreed to load map tiles from the third-party tile provider (this visit only). */
  mapConsent: boolean;
  setMapConsent: (value: boolean) => void;
}

const LocationContext = createContext<LocationContextValue | null>(null);

/**
 * Holds the chosen origin in memory only: it is never written to storage, cookies or the URL,
 * and disappears when the tab is closed. No movement history is recorded.
 */
export function LocationProvider({ children }: { children: ReactNode }) {
  const [origin, setOrigin] = useState<Origin | null>(null);
  const [mapConsent, setMapConsent] = useState(false);
  const value = useMemo(
    () => ({ origin, setOrigin, mapConsent, setMapConsent }),
    [origin, mapConsent],
  );
  return <LocationContext.Provider value={value}>{children}</LocationContext.Provider>;
}

export function useLocation(): LocationContextValue {
  const value = useContext(LocationContext);
  if (!value) throw new Error("useLocation must be used inside <LocationProvider>");
  return value;
}
