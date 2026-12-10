import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LoginForm } from "@/app/login/login-form";
import { RegisterForm } from "@/app/register/register-form";
import { AuthContext, type AuthContextValue } from "@/components/auth/auth-provider";
import { RequireAuth } from "@/components/auth/require-auth";
import { ApiError } from "@/services/api-client";
import type { Me } from "@/types/api";

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  useSearchParams: () => new URLSearchParams("next=/account/verification"),
  usePathname: () => "/account",
}));

const me: Me = {
  user: {
    id: "u1",
    email: "s@example.com",
    role: "student",
    status: "active",
    email_verified_at: null,
    is_synthetic: false,
    created_at: "2026-12-01T00:00:00Z",
  },
  profile: {
    display_name: "S",
    academic_unit: null,
    residential_hall: null,
    residency: null,
    admission_session: null,
    du_verification_status: "unverified",
    du_verified_at: null,
    student_email_domain_accepted: false,
    is_complete: true,
  },
};

function renderWithAuth(ui: React.ReactNode, overrides: Partial<AuthContextValue> = {}) {
  const value: AuthContextValue = {
    status: "anonymous",
    me: null,
    refresh: vi.fn(),
    setMe: vi.fn(),
    signIn: vi.fn(),
    signUp: vi.fn(),
    signOut: vi.fn(),
    ...overrides,
  };
  render(<AuthContext.Provider value={value}>{ui}</AuthContext.Provider>);
  return value;
}

beforeEach(() => replace.mockReset());

describe("LoginForm", () => {
  it("validates before calling the API", async () => {
    const ctx = renderWithAuth(<LoginForm />);
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(ctx.signIn).not.toHaveBeenCalled();
  });

  it("shows the API error and clears the password on failure", async () => {
    const signIn = vi
      .fn()
      .mockRejectedValue(new ApiError(401, "invalid_credentials", "Invalid email or password."));
    renderWithAuth(<LoginForm />, { signIn });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
    expect(screen.getByLabelText("Password")).toHaveValue("");
  });

  it("redirects to a safe ?next= path after signing in", async () => {
    const signIn = vi.fn().mockResolvedValue(me);
    renderWithAuth(<LoginForm />, { signIn });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "s@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "long-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/account/verification"));
  });
});

describe("RegisterForm", () => {
  it("requires matching passwords and maps duplicate-email errors", async () => {
    const signUp = vi
      .fn()
      .mockRejectedValue(
        new ApiError(409, "email_taken", "An account with this email already exists."),
      );
    renderWithAuth(<RegisterForm />, { signUp });
    fireEvent.change(screen.getByLabelText("Display name"), { target: { value: "Nadia" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "n@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "long-password-1" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), { target: { value: "different" } });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("Passwords do not match.")).toBeInTheDocument();
    expect(signUp).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "long-password-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(
      await screen.findAllByText("An account with this email already exists."),
    ).not.toHaveLength(0);
  });
});

describe("RequireAuth", () => {
  it("redirects anonymous visitors to sign in", async () => {
    renderWithAuth(<RequireAuth>secret</RequireAuth>);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login?next=%2Faccount"));
    expect(screen.queryByText("secret")).not.toBeInTheDocument();
  });

  it("sends users who just signed out home, not to the login page", async () => {
    renderWithAuth(<RequireAuth>secret</RequireAuth>, { status: "signed_out" });
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
  });

  it("blocks users without the required role", () => {
    renderWithAuth(<RequireAuth roles={["admin"]}>admin area</RequireAuth>, {
      status: "authenticated",
      me,
    });
    expect(screen.getByRole("alert")).toHaveTextContent("do not have permission");
    expect(screen.queryByText("admin area")).not.toBeInTheDocument();
  });

  it("renders children for permitted users", () => {
    renderWithAuth(<RequireAuth roles={["student"]}>student area</RequireAuth>, {
      status: "authenticated",
      me,
    });
    expect(screen.getByText("student area")).toBeInTheDocument();
  });
});
