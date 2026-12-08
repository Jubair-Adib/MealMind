import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SurveyResults } from "@/app/about/survey/survey-results";
import { FieldSurveyList } from "@/app/admin/survey/field-survey-list";
import { BarList } from "@/components/survey/bar-list";
import type { SurveySummary } from "@/types/survey";

// The committed aggregate summary the API serves (no personal data), minus admin-only fields.
const full = JSON.parse(
  readFileSync(
    resolve(
      __dirname,
      "../../../../services/api/src/mealmind_api/modules/survey/data/du_food_survey_2026_summary.json",
    ),
    "utf8",
  ),
) as SurveySummary & { field_survey_candidates: unknown; raw_sha256: string };
const { field_survey_candidates, raw_sha256: _hash, ...summary } = full;

const api = vi.hoisted(() => ({
  getSurveySummary: vi.fn(),
  getFieldSurveyCandidates: vi.fn(),
}));
vi.mock("@/services/survey", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/survey")>()),
  ...api,
}));

beforeEach(() => {
  api.getSurveySummary.mockResolvedValue(summary);
  api.getFieldSurveyCandidates.mockResolvedValue({
    n: 51,
    ...(field_survey_candidates as object),
    note: "Mentions only.",
  });
});

describe("BarList", () => {
  it("prints every value as text and hides the bars from assistive tech", () => {
    render(
      <BarList
        label="Example"
        max={10}
        items={[
          { label: "A", value: 5, display: "50% (5)" },
          { label: "B", value: 0, display: "0% (0)" },
        ]}
      />,
    );
    const list = screen.getByRole("list", { name: "Example" });
    expect(within(list).getByText("50% (5)")).toBeInTheDocument();
    expect(within(list).getByText("0% (0)")).toBeInTheDocument();
    expect(list.querySelectorAll('[aria-hidden="true"]')).toHaveLength(2);
  });
});

describe("Survey results page", () => {
  it("shows the sample size, the caveat and the defaults MealMind derives", async () => {
    render(<SurveyResults />);
    expect(await screen.findByText("51")).toBeInTheDocument();
    expect(screen.getByText(/class survey, not a census/i)).toBeInTheDocument();
    expect(screen.getByText(/not representative of all University of Dhaka/i)).toBeInTheDocument();
    expect(screen.getByText(/Default budget Tk 80/)).toBeInTheDocument();
    const importance = screen.getByRole("list", { name: "Average importance of each factor" });
    expect(within(importance).getAllByRole("listitem")).toHaveLength(10);
    expect(screen.getByRole("heading", { name: "Trade-offs" })).toBeInTheDocument();
    // Ratings of students' current places are explained as unlinked to any listing.
    expect(screen.getByText(/never become a place's rating/i)).toBeInTheDocument();
  });

  it("offers a retry when loading fails", async () => {
    api.getSurveySummary.mockRejectedValueOnce(new Error("down"));
    render(<SurveyResults />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not be loaded/i);
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});

describe("Admin field-survey list", () => {
  it("lists the most-mentioned places first with the no-publishing note", async () => {
    render(<FieldSurveyList />);
    const rows = await screen.findAllByRole("row");
    expect(rows[1]).toHaveTextContent("TSC cafeteria / TSC area");
    expect(screen.getByText("Mentions only.")).toBeInTheDocument();
  });
});
