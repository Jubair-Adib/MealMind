import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CrowdMonitor } from "@/app/crowd/crowd-monitor";
import { PlaceCrowd } from "@/components/crowd/place-crowd";
import { waitLabel } from "@/components/crowd/crowd-meter";
import type { CrowdPlace, CrowdStatus, PlaceCrowd as PlaceCrowdData } from "@/types/api";

const api = vi.hoisted(() => ({
  getCrowd: vi.fn(),
  getPlaceCrowd: vi.fn(),
  reportCrowd: vi.fn(),
}));
vi.mock("@/services/crowd", () => api);
const auth = vi.hoisted(() => ({ me: null as null | { user: { id: string } } }));
vi.mock("@/hooks/use-auth", () => ({ useAuth: () => ({ me: auth.me, status: "ready" }) }));

const live = (patch: Partial<CrowdStatus> = {}): CrowdStatus => ({
  live: true,
  level: "moderate",
  wait_band: "10_to_20",
  wait_min_minutes: 10,
  wait_max_minutes: 20,
  source: "student",
  reports: 3,
  confidence: "medium",
  updated_at: "2026-12-05T06:55:00Z",
  age_minutes: 4,
  live_minutes: 30,
  ...patch,
});
const stale: CrowdStatus = {
  ...live(),
  live: false,
  level: null,
  wait_band: null,
  wait_min_minutes: null,
  wait_max_minutes: null,
  source: null,
  reports: 0,
  confidence: null,
  age_minutes: 95,
};
const place = (name: string, status: CrowdStatus): CrowdPlace => ({
  id: name,
  slug: name.toLowerCase().replace(/ /g, "-"),
  name,
  category_name: "Canteen",
  area_name: "TSC",
  synthetic_dataset: "demo",
  status,
});

describe("live crowd", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    auth.me = null;
  });

  it("formats waiting bands", () => {
    expect(waitLabel({ wait_min_minutes: 0, wait_max_minutes: 5 })).toBe("under 5 min");
    expect(waitLabel({ wait_min_minutes: 10, wait_max_minutes: 20 })).toBe("10–20 min");
    expect(waitLabel({ wait_min_minutes: 20, wait_max_minutes: null })).toBe("over 20 min");
  });

  it("lists live places with level and wait, and old ones only as not live", async () => {
    api.getCrowd.mockResolvedValue({
      live: [
        place("Quiet Canteen", live({ level: "low", source: "staff", reports: 1 })),
        place("Busy Canteen", live()),
      ],
      not_live: [place("Old Canteen", stale)],
      live_minutes: 30,
      generated_at: "2026-12-05T07:00:00Z",
    });
    render(<CrowdMonitor />);
    expect(await screen.findByText("Quiet Canteen")).toBeTruthy();
    expect(screen.getByText("Low")).toBeTruthy();
    expect(screen.getByText("Moderate")).toBeTruthy();
    expect(screen.getAllByText("10–20 min")).toHaveLength(2);
    expect(screen.getByText(/Updated by canteen staff/)).toBeTruthy();
    expect(screen.getByText(/From 3 student reports \(medium confidence\)/)).toBeTruthy();
    expect(screen.getByText("Last report 1 h ago")).toBeTruthy();
    // The stale place never shows a level.
    expect(screen.getAllByText(/Low|Moderate|Busy$/).length).toBe(2);
  });

  it("says so when nothing is live", async () => {
    api.getCrowd.mockResolvedValue({
      live: [],
      not_live: [],
      live_minutes: 30,
      generated_at: "2026-12-05T07:00:00Z",
    });
    render(<CrowdMonitor />);
    expect(await screen.findByText("No live reports right now")).toBeTruthy();
  });

  it("asks signed-out visitors to sign in and shows a stale status as not live", async () => {
    api.getPlaceCrowd.mockResolvedValue({ status: stale, you: null } satisfies PlaceCrowdData);
    render(<PlaceCrowd slug="old" />);
    expect(await screen.findByText(/too old to show as the current crowd/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sign in" })).toBeTruthy();
  });

  it("lets a student report and then shows the cooldown", async () => {
    auth.me = { user: { id: "u1" } };
    api.getPlaceCrowd.mockResolvedValue({
      status: stale,
      you: { can_report: true, reason: null, source: "student", next_report_at: null },
    });
    api.reportCrowd.mockResolvedValue({
      status: live({
        level: "busy",
        wait_band: "over_20",
        wait_min_minutes: 20,
        wait_max_minutes: null,
        reports: 1,
        confidence: "low",
        age_minutes: 0,
      }),
      you: {
        can_report: false,
        reason: "You reported here recently.",
        source: "student",
        next_report_at: "2026-12-05T07:10:00Z",
      },
    });
    render(<PlaceCrowd slug="bhorer-alo" />);
    fireEvent.click(await screen.findByRole("button", { name: "Report the crowd here" }));
    const send = screen.getByRole("button", { name: "Send report" });
    expect((send as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByLabelText(/^Busy/));
    fireEvent.click(screen.getByLabelText("Over 20 min"));
    fireEvent.click(send);
    await waitFor(() =>
      expect(api.reportCrowd).toHaveBeenCalledWith("bhorer-alo", "busy", "over_20"),
    );
    expect(await screen.findByText(/your report is live/)).toBeTruthy();
    expect(screen.getByText("over 20 min")).toBeTruthy();
    expect(screen.getByText(/report here again after 1:10 pm/)).toBeTruthy();
  });
});
