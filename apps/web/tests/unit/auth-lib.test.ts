import { describe, expect, it } from "vitest";
import { readCookie, readCsrfToken } from "@/lib/csrf";
import { safeNextPath } from "@/lib/navigation";
import {
  admissionSessionError,
  displayNameError,
  emailError,
  newPasswordError,
} from "@/lib/validation";

describe("csrf cookie helpers", () => {
  it("reads plain and __Host- prefixed CSRF cookies", () => {
    expect(readCsrfToken("a=1; mm_csrf=abc.def; b=2")).toBe("abc.def");
    expect(readCsrfToken("__Host-mm_csrf=sec.ure")).toBe("sec.ure");
    expect(readCsrfToken("mm_session=secret")).toBeNull();
    expect(readCookie("x", "x=a%3Db")).toBe("a=b");
  });
});

describe("safeNextPath (open-redirect protection)", () => {
  it.each([
    ["/account/verification", "/account/verification"],
    ["https://evil.example", "/account"],
    ["//evil.example", "/account"],
    ["/\\evil.example", "/account"],
    [null, "/account"],
    ["javascript:alert(1)", "/account"],
  ])("%s -> %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });
});

describe("client-side validation mirrors the API", () => {
  it("accepts any email domain (no DU-domain requirement)", () => {
    expect(emailError("student@gmail.com")).toBeUndefined();
    expect(emailError("x@du.ac.bd")).toBeUndefined();
    expect(emailError("not-an-email")).toBeDefined();
  });
  it("enforces password length and not-email", () => {
    expect(newPasswordError("short")).toBeDefined();
    expect(newPasswordError("long enough pass")).toBeUndefined();
    expect(newPasswordError("me@example.com", "ME@example.com")).toBeDefined();
    expect(newPasswordError("x".repeat(129))).toBeDefined();
  });
  it("validates display names and admission sessions", () => {
    expect(displayNameError("A")).toBeDefined();
    expect(displayNameError("Nadia")).toBeUndefined();
    expect(admissionSessionError("2022-23")).toBeUndefined();
    expect(admissionSessionError("22-23")).toBeDefined();
  });
});
