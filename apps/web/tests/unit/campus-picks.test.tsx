import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CampusPicks } from "@/app/campus/campus-picks";
import type { CampusPick, CampusPicksResponse, CampusSection } from "@/types/api";

const api = vi.hoisted(() => ({ getCampusPicks: vi.fn() }));
vi.mock("@/services/recommendations", () => api);
vi.mock("@/services/catalog", () => ({ listAreas: () => Promise.resolve([]) }));
vi.mock("@/components/location/location-selector", () => ({ LocationSelector: () => null }));
vi.mock("@/components/location/location-provider", () => ({
  useLocation: () => ({
    origin: { kind: "area", areaSlug: "tsc", latitude: 23.73, longitude: 90.39 },
  }),
}));
const auth = vi.hoisted(() => ({ signedIn: true }));
vi.mock("@/hooks/use-auth", () => ({
  useAuth: () =>
    auth.signedIn
      ? { status: "authenticated", me: { user: { id: "u1" } } }
      : { status: "anonymous", me: null },
}));

const pick = (name: string, signal: string): CampusPick => ({
  item: {
    rank: 1,
    place: {
      slug: name.toLowerCase().replace(/ /g, "-"),
      name,
      category: { slug: "canteen", name: "Canteen" },
      area: { slug: "tsc", name: "TSC", kind: "landmark" },
      prices: { min_bdt: 45 },
      rating: { overall_mean: 4.5, review_count: 4 },
      distance: { straight_line_m: 420, estimated_walk_m: 546, estimated_walk_minutes: 8 },
      is_synthetic: true,
      synthetic_dataset: "demo",
    },
    score: 0.7,
    confidence: 0.8,
    confidence_label: "high",
    components: [],
    explanation: { summary: "", strengths: [], tradeoffs: [] },
    ml: null,
  } as unknown as CampusPick["item"],
  final_score: 0.6,
  popularity: 0.375,
  students: 3,
  signal,
});

const section = (patch: Partial<CampusSection>): CampusSection => ({
  key: "department_popular",
  title: "Popular among CSE students",
  rule: "Rated 4★ or more by at least 3 CSE students.",
  status: "ok",
  anchor: null,
  picks: [],
  ...patch,
});

const response = (sections: CampusSection[], patch: Partial<CampusPicksResponse> = {}) =>
  ({
    department: "Computer Science and Engineering",
    hall: "Kabi Jasimuddin Hall",
    context: { budget_bdt: 80, max_walk_minutes: 15 },
    popularity_weight: 0.3,
    min_students: 3,
    sections,
    notes: ["Popularity counts published reviews of 4★ or more by other students."],
    ...patch,
  }) as unknown as CampusPicksResponse;

describe("campus picks", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    auth.signedIn = true;
  });

  it("shows each section with the popularity signal, match and walking estimate", async () => {
    api.getCampusPicks.mockResolvedValue(
      response([
        section({ picks: [pick("Bhorer Alo", "3 CSE students rated it 4★+")] }),
        section({
          key: "near_department",
          title: "Popular near Curzon Hall",
          anchor: { slug: "curzon", name: "Curzon Hall", kind: "department" },
          picks: [pick("Nilkhet Bhaat Ghor", "5 students rated it 4★+")],
        }),
        section({ key: "hidden_gems", title: "Hidden gems near your department", status: "empty" }),
      ]),
    );
    render(<CampusPicks />);
    const dept = within(
      (await screen.findByRole("heading", { name: "Popular among CSE students" })).closest(
        "section",
      )!,
    );
    expect(dept.getByText("Bhorer Alo")).toBeTruthy();
    expect(dept.getByText("3 CSE students rated it 4★+")).toBeTruthy();
    expect(dept.getByLabelText("Match 60 out of 100")).toBeTruthy();
    expect(screen.getByText(/~8 min from Curzon Hall/)).toBeTruthy();
    expect(screen.getByText(/Nothing here yet within your budget/)).toBeTruthy();
    expect(screen.getByText(/Both are hard limits/)).toBeTruthy();
    expect(api.getCampusPicks).toHaveBeenCalledWith(
      expect.objectContaining({ origin: expect.objectContaining({ areaSlug: "tsc" }) }),
      expect.anything(),
    );
  });

  it("asks for the profile details it needs", async () => {
    api.getCampusPicks.mockResolvedValue(
      response(
        [
          section({
            title: "Popular in your department",
            rule: "Add your department to your profile to see this.",
            status: "needs_department",
          }),
        ],
        { department: null },
      ),
    );
    render(<CampusPicks />);
    expect(await screen.findByText(/Add your department to your profile to see what/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Edit profile" }).getAttribute("href")).toBe(
      "/profile/setup",
    );
  });

  it("asks signed-out visitors to sign in", () => {
    auth.signedIn = false;
    render(<CampusPicks />);
    expect(screen.getByText("Sign in to see your campus picks")).toBeTruthy();
    expect(api.getCampusPicks).not.toHaveBeenCalled();
  });
});
