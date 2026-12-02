import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

describe("credential storage policy", () => {
  it("never uses localStorage/sessionStorage/IndexedDB for auth state", () => {
    const offenders = files(join(__dirname, "../../src"))
      .filter((f) => /\.(ts|tsx)$/.test(f))
      // Detect API usage (e.g. `localStorage.setItem`), ignoring mentions in comments.
      .filter((f) => {
        const code = readFileSync(f, "utf8")
          .replace(/\/\*[\s\S]*?\*\//g, "")
          .replace(/^\s*\/\/.*$/gm, "");
        return /\b(localStorage|sessionStorage|indexedDB)\b/.test(code);
      });
    expect(offenders).toEqual([]);
  });
});
