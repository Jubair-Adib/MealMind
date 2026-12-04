import { readFileSync } from "node:fs";
import { join } from "node:path";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CreditsPage from "@/app/about/credits/page";
import { SavedPlaces } from "@/app/account/saved/saved-places";
import manifest from "@/app/manifest";
import { PriceTicket } from "@/components/catalog/price-ticket";
import { ToastProvider, useToast } from "@/components/ui/toast";
import { FOOD_IMAGES } from "@/lib/food-images";

const authState = vi.hoisted(() => ({ role: "moderator" as string }));
vi.mock("@/hooks/use-auth", () => ({
  useAuth: () => ({
    status: "authenticated",
    me: { user: { role: authState.role }, profile: { display_name: "Test" } },
    signOut: vi.fn(),
  }),
}));
vi.mock("next/navigation", () => ({
  usePathname: () => "/admin/moderation",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

afterEach(() => vi.unstubAllGlobals());

// ---- service worker ---------------------------------------------------------------------

type Strategy = (request: { url: string; method: string; mode: string }) => string;

function loadServiceWorker(): { strategy: Strategy; source: string } {
  const source = readFileSync(join(__dirname, "../../public/sw.js"), "utf8");
  const fakeSelf: Record<string, unknown> = {
    location: { origin: "https://mealmind.test" },
    addEventListener: () => undefined,
  };
  new Function("self", "caches", source)(fakeSelf, {});
  return { strategy: fakeSelf.__mealmindStrategyFor as Strategy, source };
}

describe("service worker caching rules", () => {
  const { strategy, source } = loadServiceWorker();
  const req = (path: string, extra: Partial<{ method: string; mode: string }> = {}) => ({
    url: path.startsWith("http") ? path : `https://mealmind.test${path}`,
    method: "GET",
    mode: "cors",
    ...extra,
  });

  it("never caches API responses, private pages or other origins", () => {
    for (const path of [
      "/api/v1/auth/me",
      "/api/v1/recommendations?mode=best_overall",
      "/api/v1/me/favorites",
      "/api/v1/admin/ml/models",
      "/api/v1/places/x/reviews",
    ]) {
      expect(strategy(req(path))).toBe("network-only");
    }
    expect(strategy(req("/account", { mode: "same-origin" }))).toBe("network-only");
    expect(strategy(req("https://tile.openstreetmap.org/1/1/1.png"))).toBe("ignore");
    expect(strategy(req("/api/v1/auth/login", { method: "POST" }))).toBe("ignore");
  });

  it("caches only public static assets and falls back to the offline page for navigation", () => {
    expect(strategy(req("/_next/static/chunks/app.js"))).toBe("cache-first");
    expect(strategy(req("/fonts/hind-siliguri-latin-400.woff2"))).toBe("cache-first");
    expect(strategy(req("/images/food/fuchka-640.jpg"))).toBe("cache-first");
    expect(strategy(req("/icons/icon-192.png"))).toBe("cache-first");
    expect(strategy(req("/places/abc", { mode: "navigate" }))).toBe("navigate");
    const precache = source.slice(source.indexOf("const PRECACHE"), source.indexOf("];"));
    expect(precache).toContain("OFFLINE_URL");
    expect(source).toContain('const OFFLINE_URL = "/offline.html";');
    expect(precache).not.toMatch(/\/api\/|\/account|\/admin|\/recommendations/);
  });

  it("waits for the page before activating a new version", () => {
    expect(source).toContain('event.data.type === "SKIP_WAITING"');
    expect(source).not.toMatch(/addEventListener\("install"[\s\S]{0,200}skipWaiting/);
  });
});

describe("web app manifest", () => {
  it("is installable on Android with PNG and maskable icons", () => {
    const m = manifest();
    expect(m).toMatchObject({ display: "standalone", start_url: "/?source=pwa", scope: "/" });
    const icons = m.icons ?? [];
    expect(icons.some((i) => i.sizes === "192x192" && i.type === "image/png")).toBe(true);
    expect(icons.some((i) => i.sizes === "512x512" && i.purpose === "any")).toBe(true);
    expect(icons.some((i) => i.purpose === "maskable" && i.sizes === "512x512")).toBe(true);
    expect(m.theme_color).toMatch(/^#[0-9a-f]{6}$/);
    expect(m.background_color).toMatch(/^#[0-9a-f]{6}$/);
    expect((m.shortcuts ?? []).map((s) => s.url)).toEqual([
      "/places?source=pwa-shortcut",
      "/recommendations?source=pwa-shortcut",
    ]);
  });
});

// ---- components ---------------------------------------------------------------------------

describe("PriceTicket", () => {
  it("labels taka amounts and unknown prices for screen readers", () => {
    render(
      <>
        <PriceTicket amount={40} prefix="from" />
        <PriceTicket amount={null} />
      </>,
    );
    expect(screen.getByLabelText("from Tk 40")).toBeInTheDocument();
    expect(screen.getByLabelText("Price not known")).toBeInTheDocument();
  });
});

function ToastHarness() {
  const toast = useToast();
  return (
    <button
      type="button"
      onClick={() =>
        toast.show({
          tone: "info",
          persistent: true,
          message: "A new version of MealMind is ready.",
          action: { label: "Reload", onClick: () => undefined },
        })
      }
    >
      Trigger
    </button>
  );
}

describe("Toasts", () => {
  it("announce in a live region and can be acted on or dismissed", () => {
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Trigger" }));
    const toast = screen.getByRole("status");
    expect(toast).toHaveTextContent("A new version of MealMind is ready.");
    expect(toast.parentElement).toHaveAttribute("aria-live", "polite");
    fireEvent.click(within(toast).getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("status")).toBeNull();
  });
});

describe("Admin navigation", () => {
  it("shows moderators only the sections they may use", async () => {
    authState.role = "moderator";
    const { AdminNav } = await import("@/app/admin/admin-nav");
    const { unmount } = render(<AdminNav />);
    const nav = screen.getByRole("navigation", { name: "Manage sections" });
    expect(within(nav).getByRole("link", { name: "Review moderation" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).queryByRole("link", { name: "Learned ranking" })).toBeNull();
    expect(within(nav).queryByRole("link", { name: "Places and menus" })).toBeNull();
    unmount();
    authState.role = "admin";
    render(<AdminNav />);
    expect(screen.getByRole("link", { name: "Learned ranking" })).toHaveAttribute(
      "href",
      "/admin/ml",
    );
  });
});

describe("Saved places", () => {
  it("lists saved places and removes one with a real request", async () => {
    const place = {
      id: "p1",
      slug: "adda-cafe",
      name: "Adda Café",
      category: { slug: "cafe", name: "Café" },
      area: { slug: "palashi", name: "Palashi", kind: "commercial_area" },
      prices: { min_bdt: 10, max_bdt: 110, known_price_items: 7, unknown_price_items: 0 },
      rating: { overall_mean: 3.7, review_count: 15 },
      is_synthetic: true,
      synthetic_dataset: "demo",
    };
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (String(url).includes("/auth/csrf")) return Response.json({});
      if (init?.method === "DELETE") return new Response(null, { status: 204 });
      return Response.json([place]);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<SavedPlaces />);
    expect(await screen.findByRole("link", { name: "Adda Café" })).toHaveAttribute(
      "href",
      "/places/adda-cafe",
    );
    expect(screen.getByLabelText("from Tk 10")).toBeInTheDocument();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Remove Adda Café" }));
    });
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Removed Adda Café"));
    const del = fetchMock.mock.calls.find(
      ([, i]) => (i as RequestInit | undefined)?.method === "DELETE",
    );
    expect(String(del?.[0])).toContain("/me/favorites/adda-cafe");
  });
});

describe("Credits", () => {
  it("credits every photograph with its author, licence and source", () => {
    render(<CreditsPage />);
    for (const img of Object.values(FOOD_IMAGES)) {
      expect(screen.getAllByAltText(img.alt).length).toBeGreaterThan(0);
      expect(
        screen.getAllByText(
          new RegExp(`By ${img.credit.author.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`),
        ).length,
      ).toBeGreaterThan(0);
      expect(img.credit.licenseUrl).toMatch(/^https:\/\/creativecommons\.org\/licenses\//);
      expect(img.credit.source).toMatch(/^https:\/\/commons\.wikimedia\.org\/wiki\/File:/);
      expect(img.src).toMatch(/^\/images\/food\//); // local copies, never hotlinked
    }
    expect(screen.getAllByText(/SIL Open Font License/).length).toBe(2);
  });
});
