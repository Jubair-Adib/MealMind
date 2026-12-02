import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PlacesExplorer } from "@/app/places/places-explorer";
import { FALLBACK_MESSAGES, GettingThere } from "@/components/location/getting-there";
import { LocationProvider } from "@/components/location/location-provider";
import { LocationSelector } from "@/components/location/location-selector";
import {
  GeolocationError,
  formatDistance,
  inServiceArea,
  requestCurrentLocation,
  roundCoordinate,
  walkLabel,
} from "@/lib/location";
import {
  DEFAULT_ATTRIBUTION,
  DEFAULT_TILE_URL,
  isValidTileUrl,
  tileConfig,
} from "@/lib/map-config";
import { originQuery, placeQueryString } from "@/services/catalog";
import type { Area, PlaceDetail, PlaceListItem, RouteResponse } from "@/types/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/places",
  useSearchParams: () => new URLSearchParams("walk=10"),
}));

afterEach(() => vi.unstubAllGlobals());

type Success = (p: { coords: { latitude: number; longitude: number; accuracy: number } }) => void;
type Failure = (e: { code: number; PERMISSION_DENIED: 1; TIMEOUT: 3 }) => void;

function fakeGeolocation(behaviour: (ok: Success, fail: Failure) => void) {
  return {
    getCurrentPosition: vi.fn((ok: Success, fail: Failure) => behaviour(ok, fail)),
  } as unknown as Geolocation;
}

const failWith = (code: number) => (_ok: Success, fail: Failure) =>
  fail({ code, PERMISSION_DENIED: 1, TIMEOUT: 3 });

describe("browser geolocation", () => {
  it("refuses on insecure pages without asking the browser", async () => {
    const geolocation = fakeGeolocation(() => undefined);
    await expect(
      requestCurrentLocation({ isSecureContext: false, geolocation }),
    ).rejects.toMatchObject({ problem: "insecure_context" });
    expect(geolocation.getCurrentPosition).not.toHaveBeenCalled();
  });

  it.each([
    [1, "denied"],
    [2, "unavailable"],
    [3, "timeout"],
  ])("maps error code %i to %s", async (code, problem) => {
    const geolocation = fakeGeolocation(failWith(code));
    const error = await requestCurrentLocation({ isSecureContext: true, geolocation }).catch(
      (e: unknown) => e,
    );
    expect(error).toBeInstanceOf(GeolocationError);
    expect(error).toMatchObject({ problem });
  });

  it("reports unsupported browsers", async () => {
    await expect(
      requestCurrentLocation({ isSecureContext: true, geolocation: undefined }),
    ).rejects.toMatchObject({ problem: "unsupported" });
  });

  it("rounds positions to ~11 m and rejects points outside the service area", async () => {
    const inside = fakeGeolocation((ok) =>
      ok({ coords: { latitude: 23.733456, longitude: 90.392512, accuracy: 12.6 } }),
    );
    await expect(
      requestCurrentLocation({ isSecureContext: true, geolocation: inside }),
    ).resolves.toEqual({
      kind: "gps",
      latitude: 23.7335,
      longitude: 90.3925,
      accuracy: 13,
      label: "Your current location",
    });
    const outside = fakeGeolocation((ok) =>
      ok({ coords: { latitude: 22.35, longitude: 91.78, accuracy: 10 } }),
    );
    await expect(
      requestCurrentLocation({ isSecureContext: true, geolocation: outside }),
    ).rejects.toMatchObject({ problem: "outside_area" });
  });

  it("checks the service box and rounding helpers", () => {
    expect(inServiceArea(23.73, 90.395)).toBe(true);
    expect(inServiceArea(90.395, 23.73)).toBe(false);
    expect(roundCoordinate(23.73201)).toBe(23.732);
  });
});

describe("distance labels", () => {
  it("rounds distances and always rounds walking minutes up", () => {
    expect(formatDistance(287)).toBe("290 m");
    expect(formatDistance(1520)).toBe("1.5 km");
    expect(
      walkLabel({ straight_line_m: 400, estimated_walk_m: 520, estimated_walk_minutes: 6.93 }),
    ).toBe("≈ 400 m away · ~7 min walk");
    expect(walkLabel({ straight_line_m: 0, estimated_walk_m: 0, estimated_walk_minutes: 0 })).toBe(
      "≈ 0 m away · ~1 min walk",
    );
  });

  it("sends an area slug or rounded coordinates, never more precision", () => {
    const pin = { kind: "pin" as const, latitude: 23.733456, longitude: 90.392512, label: "x" };
    expect(originQuery(pin, "from")).toBe("from_lat=23.7335&from_lon=90.3925");
    const area = {
      kind: "area" as const,
      areaSlug: "dev-area-north",
      latitude: 23.7335,
      longitude: 90.3925,
      label: "x",
    };
    const qs = new URLSearchParams(
      placeQueryString({ origin: area, maxWalkMinutes: 10, sort: "nearest" }),
    );
    expect(qs.get("near_area")).toBe("dev-area-north");
    expect(qs.get("near_lat")).toBeNull();
    expect(qs.get("max_walk_minutes")).toBe("10");
    expect(qs.get("sort")).toBe("nearest");
    // Without an origin, nearest sort and walking filters are never sent.
    const none = new URLSearchParams(placeQueryString({ sort: "nearest", maxWalkMinutes: 10 }));
    expect(none.get("sort")).toBeNull();
    expect(none.get("max_walk_minutes")).toBeNull();
  });
});

describe("tile configuration", () => {
  it("accepts only https templates with z/x/y and keeps attribution", () => {
    expect(isValidTileUrl(DEFAULT_TILE_URL)).toBe(true);
    expect(isValidTileUrl("http://tile.example/{z}/{x}/{y}.png")).toBe(false);
    expect(isValidTileUrl("https://tile.example/static.png")).toBe(false);
    expect(isValidTileUrl("javascript:alert(1)//{z}{x}{y}")).toBe(false);
    expect(tileConfig("http://bad/{z}/{x}/{y}.png", "Mine")).toMatchObject({
      url: DEFAULT_TILE_URL,
      attribution: DEFAULT_ATTRIBUTION,
    });
    expect(tileConfig("https://tiles.example/{z}/{x}/{y}.png", undefined).attribution).toBe(
      DEFAULT_ATTRIBUTION,
    );
    expect(tileConfig(undefined, undefined).attribution).toContain("OpenStreetMap");
  });
});

const areas: Area[] = [
  {
    slug: "dev-area-north",
    name: "[DEV] Synthetic Area North",
    kind: "other",
    latitude: 23.7335,
    longitude: 90.3925,
    has_coordinates: true,
    is_synthetic: true,
  } as Area,
  {
    slug: "tsc",
    name: "TSC",
    kind: "landmark",
    latitude: null,
    longitude: null,
    has_coordinates: false,
    is_synthetic: false,
  } as Area,
];

describe("LocationSelector", () => {
  it("offers only surveyed areas and explains failures without storing anything", async () => {
    vi.stubGlobal("isSecureContext", false);
    render(
      <LocationProvider>
        <LocationSelector areas={areas} />
      </LocationProvider>,
    );
    expect(screen.getByRole("option", { name: /TSC — location not surveyed yet/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Use my location" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/secure \(https\) pages/);
    fireEvent.change(screen.getByLabelText("Or choose an area"), {
      target: { value: "dev-area-north" },
    });
    expect(screen.getByRole("status")).toHaveTextContent(
      "From: [DEV] Synthetic Area North (DEV data)",
    );
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.queryByRole("status")).toBeNull();
  });
});

const near: PlaceListItem = {
  id: "p1",
  slug: "dev-canteen",
  name: "[DEV] Canteen",
  category: { slug: "canteen", name: "Canteen" },
  area: null,
  status: "active",
  address: null,
  prices: { min_bdt: 40, max_bdt: 50, known_price_items: 2, unknown_price_items: 0 },
  within_budget_items: null,
  verification_status: "unverified",
  last_verified_at: null,
  data_source: "synthetic_seed",
  is_synthetic: true,
  has_location: true,
  latitude: 23.7338,
  longitude: 90.3925,
  distance: { straight_line_m: 33.4, estimated_walk_m: 43.4, estimated_walk_minutes: 0.58 },
};

describe("PlacesExplorer with a location", () => {
  it("sorts nearest first, applies the walk filter and labels estimates", async () => {
    const urls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.startsWith("/api/v1/areas")) return Response.json(areas);
        if (url.startsWith("/api/v1/places?")) {
          urls.push(url);
          const located = url.includes("near_area");
          return Response.json({
            items: [located ? near : { ...near, distance: null }],
            total: 1,
            limit: 20,
            offset: 0,
            sort: located ? "nearest" : "name",
            location: located
              ? {
                  origin_source: "area",
                  area: {
                    slug: "dev-area-north",
                    name: "[DEV] Synthetic Area North",
                    kind: "other",
                  },
                  latitude: 23.7335,
                  longitude: 90.3925,
                  requested_radius_m: 1500,
                  effective_radius_m: 577,
                  max_walk_minutes: 10,
                  places_without_location: 2,
                  estimation: {},
                }
              : null,
          });
        }
        return Response.json([]);
      }),
    );
    render(
      <LocationProvider>
        <PlacesExplorer />
      </LocationProvider>,
    );
    expect(await screen.findByText("[DEV] Canteen")).toBeInTheDocument();
    // No location yet: walking chips disabled, nothing location-related sent.
    expect(screen.queryByRole("button", { name: "≤ 10 min" })).toBeNull();
    expect(urls[0]).not.toContain("max_walk_minutes");

    await waitFor(() =>
      expect(
        screen.getByRole("option", { name: "[DEV] Synthetic Area North (DEV data)" }),
      ).toBeInTheDocument(),
    );
    fireEvent.change(screen.getByLabelText("Or choose an area"), {
      target: { value: "dev-area-north" },
    });
    expect(await screen.findByText("≈ 30 m away · ~1 min walk")).toBeInTheDocument();
    const last = new URLSearchParams(urls.at(-1)!.split("?")[1]);
    expect(last.get("near_area")).toBe("dev-area-north");
    expect(last.get("sort")).toBe("nearest");
    expect(last.get("max_walk_minutes")).toBe("10");
    expect(screen.getByText("(straight-line estimate)")).toBeInTheDocument();
    expect(screen.getByText(/2 places have no surveyed location yet/)).toBeInTheDocument();
    expect(screen.getByLabelText("Sort by")).toHaveValue("nearest");
  });
});

describe("GettingThere", () => {
  const detail = {
    ...near,
    description: null,
    opening_hours_note: null,
    contact_phone: null,
    location_method: "synthetic",
    location_accuracy_m: null,
    location_observed_at: null,
    source_note: null,
    updated_at: "2026-11-20T06:00:00Z",
    observations: {
      count: 0,
      latest_observed_at: null,
      hygiene_rating_count: 0,
      hygiene_rating_mean: null,
      environment_rating_count: 0,
      environment_rating_mean: null,
      recent: [],
    },
  } as PlaceDetail;

  function stubApi(route: Partial<RouteResponse>) {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.startsWith("/api/v1/areas")) return Response.json(areas);
        if (url.startsWith("/api/v1/routing/status"))
          return Response.json({ provider: "none", routing_available: false });
        if (url.includes("/walking-route?")) {
          expect(url).toContain("from_area=dev-area-north");
          return Response.json({ place_slug: "dev-canteen", ...route });
        }
        return Response.json([]);
      }),
    );
  }

  async function chooseAreaAndRoute() {
    render(
      <LocationProvider>
        <GettingThere place={detail} />
      </LocationProvider>,
    );
    expect(screen.getByText(/synthetic development coordinates/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show walking route" })).toBeDisabled();
    await screen.findByRole("option", { name: "[DEV] Synthetic Area North (DEV data)" });
    fireEvent.change(screen.getByLabelText("Or choose an area"), {
      target: { value: "dev-area-north" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Show walking route" }));
    return screen.findByTestId("route-summary");
  }

  it("labels a fallback as a straight-line estimate and gives the reason", async () => {
    stubApi({
      method: "straight_line_estimate",
      straight_line_m: 33.4,
      distance_m: 43.4,
      duration_minutes: 1,
      geometry: null,
      fallback_reason: "not_configured",
      assumptions: { walking_speed_mps: 1.25, detour_factor: 1.3, formula: "" },
    });
    const summary = await chooseAreaAndRoute();
    expect(summary).toHaveTextContent("≈ 30 m straight-line · ~1 min walk (estimate)");
    expect(summary).toHaveTextContent("This is not a route");
    expect(summary).toHaveTextContent(FALLBACK_MESSAGES.not_configured);
    expect(summary).toHaveTextContent("30% for streets and assumes 4.5 km/h");
  });

  it("shows routed distance with provider attribution", async () => {
    stubApi({
      method: "routed",
      provider: "openrouteservice",
      attribution: "Route © openrouteservice.org by HeiGIT",
      straight_line_m: 33.4,
      distance_m: 61,
      duration_minutes: 1,
      geometry: {
        type: "LineString",
        coordinates: [
          [90.3925, 23.7335],
          [90.3925, 23.7338],
        ],
      },
      fallback_reason: null,
    });
    const summary = await chooseAreaAndRoute();
    expect(summary).toHaveTextContent("Walking route: 60 m · about 1 min");
    expect(summary).toHaveTextContent("openrouteservice.org by HeiGIT");
  });

  it("says when a place has no surveyed location", () => {
    render(
      <LocationProvider>
        <GettingThere place={{ ...detail, latitude: null, longitude: null }} />
      </LocationProvider>,
    );
    expect(screen.getByText(/has not been surveyed yet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show walking route" })).toBeNull();
  });
});
