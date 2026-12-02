import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ApiStatus } from "@/components/system/api-status";
import type { HealthResponse } from "@/types/api";

const healthy: HealthResponse = {
  status: "ok",
  service: "mealmind-api",
  version: "0.1.0",
  environment: "test",
  timestamp: "2026-12-01T00:00:00Z",
  checks: { database: "ok", postgis: "ok" },
};

describe("ApiStatus", () => {
  it("shows API and database status when healthy", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(healthy)));
    render(<ApiStatus />);
    expect(await screen.findByText(/API ok · v0\.1\.0 \(test\)/)).toBeInTheDocument();
    expect(screen.getByText(/Database: ok · PostGIS: ok/)).toBeInTheDocument();
  });

  it("shows which dependency is down when the API reports degraded (503)", async () => {
    const degraded: HealthResponse = {
      ...healthy,
      status: "degraded",
      checks: { database: "unavailable", postgis: "unavailable" },
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(degraded, { status: 503 })));
    render(<ApiStatus />);
    expect(await screen.findByText(/API degraded/)).toBeInTheDocument();
    expect(screen.getByText(/Database: unavailable/)).toBeInTheDocument();
  });

  it("shows an error state when the API is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    render(<ApiStatus />);
    expect(await screen.findByText(/API unreachable/)).toBeInTheDocument();
  });
});
