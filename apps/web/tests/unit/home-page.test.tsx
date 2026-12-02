import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";

describe("HomePage", () => {
  it("renders the heading, a search form that leads to discovery, and browse links", () => {
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(new Promise(() => {})));
    render(<HomePage />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Eat well near campus, on a student budget" }),
    ).toBeInTheDocument();
    const search = screen.getByRole("search");
    expect(search).toHaveAttribute("action", "/places");
    expect(screen.getByLabelText("Search places or dishes")).toHaveAttribute("name", "q");
    expect(screen.getByRole("link", { name: "Explore places" })).toHaveAttribute("href", "/places");
    expect(screen.getByRole("link", { name: "Meals under Tk 80" })).toHaveAttribute(
      "href",
      "/places?budget=80",
    );
  });
});
