import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DemoBanner } from "@/components/layout/demo-banner";
import { RatingSummary } from "@/components/reviews/rating-summary";
import { ReviewForm } from "@/components/reviews/review-form";
import { AuthorBadge } from "@/components/reviews/review-item";
import { StarInput } from "@/components/reviews/stars";
import { authorBadge, todayInDhaka } from "@/lib/reviews-format";
import type { RatingSummary as Summary, Review } from "@/types/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/places/x",
  useSearchParams: () => new URLSearchParams(),
}));

afterEach(() => vi.unstubAllGlobals());

function review(author: Partial<Review["author"]> = {}): Review {
  return {
    id: "r1",
    place: { slug: "p", name: "Place", is_synthetic: false },
    author: {
      display_name: "Nusrat A.",
      du_status: "unverified",
      is_verified_du_student: false,
      simulated_verified: false,
      is_synthetic: false,
      synthetic_dataset: null,
      ...author,
    },
    rating_overall: 4,
    rating_taste: null,
    rating_food_quality: 4,
    rating_hygiene: null,
    rating_environment: null,
    rating_value: null,
    comment: null,
    visited_on: null,
    status: "published",
    is_own: false,
    edited: false,
    created_at: "2026-11-20T06:00:00Z",
    updated_at: "2026-11-20T06:00:00Z",
  };
}

describe("author badges never overstate verification", () => {
  it("labels real verified, demo and dev reviewers distinctly", () => {
    expect(authorBadge(review({ is_verified_du_student: true, du_status: "verified" }))).toEqual({
      label: "Verified DU email",
      tone: "verified",
    });
    expect(authorBadge(review())).toBeNull();
    const demo = review({
      is_synthetic: true,
      synthetic_dataset: "demo",
      simulated_verified: true,
    });
    expect(authorBadge(demo)?.label).toBe("Demo reviewer · simulated verified");
    expect(
      authorBadge(review({ is_synthetic: true, synthetic_dataset: "dev_fixture" }))?.label,
    ).toBe("DEV test account");
    render(<AuthorBadge review={demo} />);
    expect(screen.getByText("Demo reviewer · simulated verified")).toBeInTheDocument();
    expect(screen.queryByText("Verified DU email")).toBeNull();
  });
});

describe("StarInput", () => {
  it("is a keyboard-operable radio group", () => {
    const onChange = vi.fn();
    render(<StarInput label="Overall" required value={3} onChange={onChange} />);
    const group = screen.getByRole("radiogroup", { name: /Overall/ });
    expect(screen.getByRole("radio", { name: /3 stars/ })).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(group, { key: "ArrowRight" });
    expect(onChange).toHaveBeenLastCalledWith(4);
    fireEvent.keyDown(group, { key: "Home" });
    expect(onChange).toHaveBeenLastCalledWith(1);
    fireEvent.click(screen.getByRole("radio", { name: /5 stars/ }));
    expect(onChange).toHaveBeenLastCalledWith(5);
  });

  it("optional ratings can be cleared", () => {
    const onChange = vi.fn();
    render(<StarInput label="Hygiene" value={2} onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(onChange).toHaveBeenCalledWith(null);
  });
});

const summary: Summary = {
  review_count: 4,
  verified_review_count: 1,
  overall: { mean: 3.75, count: 4 },
  taste: { mean: 4, count: 2 },
  food_quality: { mean: 3.5, count: 4 },
  hygiene: { mean: null, count: 0 },
  environment: { mean: 3, count: 1 },
  value: { mean: 4, count: 3 },
  distribution: { "1": 0, "2": 1, "3": 0, "4": 2, "5": 1 },
  last_review_at: null,
  synthetic_review_count: 0,
  hygiene_note: "Hygiene ratings are subjective student impressions.",
};

describe("RatingSummary", () => {
  it("shows means with counts and never fills unknown hygiene", () => {
    render(<RatingSummary summary={summary} />);
    expect(screen.getByTestId("overall-mean")).toHaveTextContent("3.8");
    expect(
      screen.getByText(/4 student reviews · 1 by reviewers with a verified DU email/),
    ).toBeInTheDocument();
    const hygiene = screen.getByText("Hygiene (student impression)").closest("div");
    expect(hygiene).toHaveTextContent("—");
    expect(hygiene).toHaveTextContent("(no ratings yet)");
    expect(screen.getByText("Few reviews so far", { exact: false })).toBeInTheDocument();
  });
});

describe("ReviewForm", () => {
  it("requires overall and food quality, then sends a clean payload", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.includes("/auth/csrf")) return Response.json({ csrf_token: "t" });
      expect(init?.method).toBe("PUT");
      return Response.json({ ...review(), is_own: true }, { status: 201 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const onSaved = vi.fn();
    render(<ReviewForm slug="kacchi-ghor" existing={null} onSaved={onSaved} />);
    fireEvent.click(screen.getByRole("button", { name: "Publish review" }));
    expect(await screen.findByText("Choose an overall rating.")).toBeInTheDocument();
    expect(screen.getByText("Rate the food quality.")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("radio", { name: /4 stars/ })[0]!);
    fireEvent.click(screen.getAllByRole("radio", { name: /5 stars/ })[1]!);
    fireEvent.change(screen.getByLabelText("Comment (optional)"), {
      target: { value: "  Good tehari.  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Publish review" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT")!;
    expect(put[0]).toContain("/places/kacchi-ghor/reviews/me");
    expect(JSON.parse(put[1].body as string)).toEqual({
      rating_overall: 4,
      rating_food_quality: 5,
      rating_taste: null,
      rating_hygiene: null,
      rating_environment: null,
      rating_value: null,
      comment: "Good tehari.",
      visited_on: todayInDhaka(),
    });
  });
});

describe("DemoBanner", () => {
  it("appears only when the server reports demo mode", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        Response.json({
          institution: {
            slug: "du",
            name: "University of Dhaka",
            short_name: "DU",
            timezone: "Asia/Dhaka",
          },
          demo_mode: true,
          synthetic_datasets_visible: ["demo"],
        }),
      ),
    );
    render(<DemoBanner />);
    expect(await screen.findByTestId("demo-banner")).toHaveTextContent(
      "Synthetic demonstration data",
    );
  });

  it("stays hidden otherwise", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        Response.json({ institution: {}, demo_mode: false, synthetic_datasets_visible: [] }),
      );
    vi.stubGlobal("fetch", fetchMock);
    render(<DemoBanner />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.queryByTestId("demo-banner")).toBeNull();
  });
});
