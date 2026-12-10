"use client";

import { UserCog } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/api-client";
import { assignManager, listManagers, removeManager } from "@/services/canteen-demand";
import type { CanteenManager } from "@/types/api";

/** Admin only: who runs this canteen. Managers see and record only their own canteens. */
export function ManagersPanel({ placeId, placeName }: { placeId: string; placeName: string }) {
  const [managers, setManagers] = useState<CanteenManager[] | null>(null);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listManagers(placeId, controller.signal)
      .then(setManagers)
      .catch((e: unknown) => {
        if (!controller.signal.aborted) {
          setStatus(e instanceof ApiError ? e.message : "Could not load the managers.");
        }
      });
    return () => controller.abort();
  }, [placeId]);

  async function add(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      setManagers(await assignManager(placeId, email.trim()));
      setStatus(`${email.trim()} now manages ${placeName}. They must sign in again.`);
      setEmail("");
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Could not add the manager.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(manager: CanteenManager) {
    try {
      await removeManager(placeId, manager.user_id);
      setManagers((list) => (list ?? []).filter((m) => m.user_id !== manager.user_id));
      setStatus(`${manager.email} no longer manages ${placeName}.`);
    } catch (err) {
      setStatus(err instanceof ApiError ? err.message : "Could not remove the manager.");
    }
  }

  return (
    <details className="rounded-(--radius-surface) border bg-card">
      <summary className="flex cursor-pointer items-center gap-2 p-3 text-sm font-medium">
        <UserCog className="size-4" aria-hidden="true" />
        Canteen managers
        <span className="text-muted-foreground">({managers === null ? "…" : managers.length})</span>
      </summary>
      <div className="space-y-4 border-t p-4">
        <p className="text-sm text-muted-foreground">
          A canteen manager sees the dashboard, forecast and day records of the canteens assigned to
          them, and nothing else in Manage. Adding a student makes them a canteen manager; removing
          their last canteen makes them a student again. Both end their current sessions.
        </p>
        {managers && managers.length > 0 ? (
          <ul className="divide-y rounded-md border">
            {managers.map((m) => (
              <li key={m.user_id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{m.display_name ?? m.email}</span>
                  <span className="block break-all text-muted-foreground">{m.email}</span>
                </span>
                <Button
                  type="button"
                  variant="outline"
                  className="h-9"
                  onClick={() => void remove(m)}
                  aria-label={`Remove ${m.email} as manager`}
                >
                  Remove
                </Button>
              </li>
            ))}
          </ul>
        ) : managers ? (
          <p className="text-sm">No managers yet.</p>
        ) : null}
        <form onSubmit={add} className="flex flex-wrap items-end gap-3">
          <div className="min-w-0 flex-1 space-y-1.5">
            <Label htmlFor="manager-email">Student&rsquo;s account email</Label>
            <Input
              id="manager-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="off"
              className="h-10"
            />
          </div>
          <Button type="submit" className="h-10" disabled={busy || !email.trim()}>
            Add manager
          </Button>
        </form>
        {status ? (
          <p role="status" className="text-sm">
            {status}
          </p>
        ) : null}
      </div>
    </details>
  );
}
