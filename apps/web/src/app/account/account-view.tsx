"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { DuStatusBadge, EmailStatusBadge, SyntheticBadge } from "@/components/auth/status-badges";
import { FormError, SubmitButton, TextField } from "@/components/forms/fields";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/hooks/use-auth";
import { formatDateTime } from "@/lib/format";
import { hasErrors, newPasswordError, type FieldErrors } from "@/lib/validation";
import { ApiError } from "@/services/api-client";
import {
  changePassword,
  listSessions,
  logoutAll,
  requestEmailVerification,
  revokeSession,
} from "@/services/auth";
import type { SessionInfo } from "@/types/api";

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

export function EmailVerificationCard() {
  const { me } = useAuth();
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  if (!me) return null;
  const verifiedAt = me.user.email_verified_at;

  async function resend() {
    setPending(true);
    setError(null);
    try {
      const result = await requestEmailVerification();
      setMessage(
        result.status === "already_verified"
          ? "Your email is already confirmed."
          : result.delivery === "dev_outbox"
            ? "Development mode: no real email is sent. The confirmation link was saved on the server computer in .tmp/mail/."
            : result.delivery === "disabled"
              ? "Email sending is not set up on this server yet, so no link was sent. Please contact an administrator."
              : "We sent a new confirmation link. Check your inbox (and the spam folder).",
      );
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Email confirmation</CardTitle>
        <CardDescription>
          Confirms you own <span className="font-medium">{me.user.email}</span>. For a University of
          Dhaka address, confirming it also verifies your account as a DU email.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <EmailStatusBadge verifiedAt={verifiedAt} />
        {verifiedAt ? (
          <p className="text-sm text-muted-foreground">Confirmed {formatDateTime(verifiedAt)}</p>
        ) : (
          <Button
            type="button"
            variant="outline"
            className="h-10"
            onClick={resend}
            disabled={pending}
          >
            {pending ? "Sending…" : "Send confirmation link"}
          </Button>
        )}
        {message ? (
          <p role="status" className="text-sm">
            {message}
          </p>
        ) : null}
        <FormError message={error} />
      </CardContent>
    </Card>
  );
}

function PasswordCard() {
  const { me, setMe } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fieldErrors: FieldErrors = {
      current: current ? undefined : "Enter your current password.",
      next: newPasswordError(next, me?.user.email),
    };
    setErrors(fieldErrors);
    setFormError(null);
    setDone(false);
    if (hasErrors(fieldErrors)) return;
    setPending(true);
    try {
      setMe(await changePassword(current, next));
      setDone(true);
      setCurrent("");
      setNext("");
    } catch (e) {
      if (e instanceof ApiError) setErrors({ next: e.fieldErrors().new_password });
      setFormError(errorMessage(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Change password</CardTitle>
        <CardDescription>
          Other devices are signed out when you change your password.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form noValidate onSubmit={onSubmit} className="space-y-4" aria-label="Change password">
          <FormError message={formError} />
          {done ? (
            <p role="status" className="text-sm text-emerald-700 dark:text-emerald-400">
              Password changed. Other sessions were signed out.
            </p>
          ) : null}
          <TextField
            id="currentPassword"
            label="Current password"
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            error={errors.current}
          />
          <TextField
            id="newPassword"
            label="New password"
            type="password"
            autoComplete="new-password"
            value={next}
            onChange={(e) => setNext(e.target.value)}
            error={errors.next}
          />
          <SubmitButton pending={pending} pendingLabel="Saving…">
            Change password
          </SubmitButton>
        </form>
      </CardContent>
    </Card>
  );
}

function SessionsCard() {
  const { setMe } = useAuth();
  const router = useRouter();
  const [sessions, setSessions] = useState<SessionInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    listSessions()
      .then(setSessions)
      .catch((e: unknown) => setError(errorMessage(e)));
  }, []);
  useEffect(load, [load]);

  async function revoke(id: string) {
    try {
      await revokeSession(id);
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  async function signOutEverywhere() {
    try {
      await logoutAll();
      setMe(null);
      router.replace("/login");
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Signed-in devices</CardTitle>
        <CardDescription>
          Sessions expire after inactivity and at most two weeks after sign-in.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <FormError message={error} />
        {sessions === null ? (
          <p role="status" className="text-sm text-muted-foreground">
            Loading sessions…
          </p>
        ) : (
          <ul className="divide-y rounded-lg border" aria-label="Active sessions">
            {sessions.map((s) => (
              <li
                key={s.id}
                className="flex flex-col gap-2 p-3 text-sm sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium">
                    {s.user_agent ?? "Unknown device"} {s.current ? "(this device)" : ""}
                  </p>
                  <p className="text-muted-foreground">
                    Last active {formatDateTime(s.last_seen_at)}
                  </p>
                </div>
                {!s.current ? (
                  <Button
                    type="button"
                    variant="outline"
                    className="h-10"
                    onClick={() => revoke(s.id)}
                  >
                    Sign out
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        <Button type="button" variant="destructive" className="h-10" onClick={signOutEverywhere}>
          Sign out of all devices
        </Button>
      </CardContent>
    </Card>
  );
}

export function AccountView() {
  const { me } = useAuth();
  if (!me) return null;
  const profile = me.profile;
  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle className="flex flex-wrap items-center gap-2">
            {profile?.display_name ?? me.user.email}
            {me.user.is_synthetic ? <SyntheticBadge /> : null}
          </CardTitle>
          <CardDescription>
            {me.user.email} · {me.user.role} · member since {formatDateTime(me.user.created_at)}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <div className="flex flex-wrap gap-2">
            <EmailStatusBadge verifiedAt={me.user.email_verified_at} />
            {profile ? <DuStatusBadge status={profile.du_verification_status} /> : null}
          </div>
          {profile ? (
            <dl className="grid grid-cols-1 gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
              <dt className="text-muted-foreground">Department</dt>
              <dd>{profile.academic_unit?.name ?? "Not set"}</dd>
              <dt className="text-muted-foreground">Hall</dt>
              <dd>{profile.residential_hall?.name ?? "Not set"}</dd>
              <dt className="text-muted-foreground">Session</dt>
              <dd>{profile.admission_session ?? "Not set"}</dd>
            </dl>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <Link
              href="/profile/setup"
              className={buttonVariants({ variant: "outline", className: "h-10" })}
            >
              {profile?.is_complete ? "Edit profile" : "Complete profile"}
            </Link>
            <Link
              href="/account/verification"
              className={buttonVariants({ variant: "outline", className: "h-10" })}
            >
              Student email status
            </Link>
            <Link
              href="/account/reviews"
              className={buttonVariants({ variant: "outline", className: "h-10" })}
            >
              My reviews
            </Link>
            <Link
              href="/account/preferences"
              className={buttonVariants({ variant: "outline", className: "h-10" })}
            >
              Recommendation preferences
            </Link>
          </div>
        </CardContent>
      </Card>
      <EmailVerificationCard />
      <PasswordCard />
      <SessionsCard />
    </>
  );
}
