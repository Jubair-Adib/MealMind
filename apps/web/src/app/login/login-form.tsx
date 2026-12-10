"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { FormError, SubmitButton, TextField } from "@/components/forms/fields";
import { useAuth } from "@/hooks/use-auth";
import { safeNextPath } from "@/lib/navigation";
import { emailError, hasErrors, type FieldErrors } from "@/lib/validation";
import { ApiError } from "@/services/api-client";

export function LoginForm() {
  const { signIn } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next: FieldErrors = {
      email: emailError(email),
      password: password ? undefined : "Enter your password.",
    };
    setErrors(next);
    setFormError(null);
    if (hasErrors(next)) return;
    setPending(true);
    try {
      const me = await signIn(email.trim(), password);
      const role = me.user.role;
      const fallback =
        role === "admin" || role === "moderator"
          ? "/admin"
          : role === "canteen_manager"
            ? "/admin/canteen-demand"
            : me.profile && !me.profile.is_complete
              ? "/profile/setup"
              : "/account";
      router.replace(safeNextPath(params.get("next"), fallback));
    } catch (error) {
      setPassword("");
      if (error instanceof ApiError) {
        setFormError(
          error.status === 429
            ? "Too many sign-in attempts. Please wait a few minutes and try again."
            : error.message,
        );
      } else {
        setFormError("Something went wrong. Please try again.");
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <form noValidate onSubmit={onSubmit} className="space-y-4" aria-label="Sign in">
      <FormError message={formError} />
      <TextField
        id="email"
        label="Email"
        type="email"
        autoComplete="email"
        inputMode="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        error={errors.email}
        required
      />
      <TextField
        id="password"
        label="Password"
        type="password"
        autoComplete="current-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        error={errors.password}
        required
      />
      <SubmitButton pending={pending} pendingLabel="Signing in…" className="w-full">
        Sign in
      </SubmitButton>
      <p className="text-sm text-muted-foreground">
        New to MealMind?{" "}
        <Link
          href="/register"
          className="font-medium text-primary underline-offset-4 hover:underline"
        >
          Create an account
        </Link>
      </p>
    </form>
  );
}
