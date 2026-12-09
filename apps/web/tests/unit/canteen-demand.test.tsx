import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DemandChart } from "@/app/admin/canteen-demand/demand-chart";
import { rowProblem } from "@/app/admin/canteen-demand/day-recorder";
import { formatDay } from "@/app/admin/canteen-demand/labels";

const row = (patch: Partial<Parameters<typeof rowProblem>[0]> = {}) => ({
  prepared: "",
  sold: "",
  leftover: "",
  soldOut: false,
  preOrders: "",
  ...patch,
});

describe("canteen day sheet validation", () => {
  it("accepts empty rows and consistent sales", () => {
    expect(rowProblem(row(), true)).toBeNull();
    expect(rowProblem(row({ prepared: "50", sold: "42", leftover: "8" }), true)).toBeNull();
    expect(rowProblem(row({ prepared: "30", sold: "30", soldOut: true }), true)).toBeNull();
  });

  it("rejects inconsistent quantities", () => {
    expect(rowProblem(row({ prepared: "10" }), true)).toMatch(/both/);
    expect(rowProblem(row({ prepared: "10", sold: "11" }), true)).toMatch(/more than prepared/);
    expect(rowProblem(row({ prepared: "10", sold: "5", leftover: "6" }), true)).toMatch(/Leftover/);
    expect(rowProblem(row({ prepared: "10", sold: "5", soldOut: true }), true)).toMatch(/Sold out/);
    expect(rowProblem(row({ preOrders: "-1" }), true)).toMatch(/whole numbers/);
    expect(rowProblem(row({ preOrders: "2.5" }), true)).toMatch(/whole numbers/);
  });

  it("only checks pre-orders on future days", () => {
    expect(rowProblem(row({ prepared: "10", preOrders: "4" }), false)).toBeNull();
  });
});

describe("demand chart", () => {
  it("names both series and offers a data table", () => {
    render(
      <DemandChart
        points={[
          { day: "2026-11-29", actual: 120, predicted: 118.4, baseline: 110 },
          { day: "2026-11-30", actual: 131, predicted: 127.2, baseline: null },
        ]}
      />,
    );
    expect(screen.getByRole("img", { name: /Meals sold and predicted per day/ })).toBeTruthy();
    expect(screen.getByText("Meals sold")).toBeTruthy();
    expect(screen.getByText("Show the numbers as a table")).toBeTruthy();
    expect(screen.getAllByRole("row")).toHaveLength(3);
  });

  it("formats service days", () => {
    expect(formatDay("2026-12-01")).toBe("Tuesday, 1 December 2026");
  });
});
