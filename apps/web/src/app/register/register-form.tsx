"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { FormError, SubmitButton, TextField } from "@/components/forms/fields";
import { useAuth } from "@/hooks/use-auth";
import {
  PASSWORD_MIN,
  displayNameError,
  emailError,
  hasErrors,
  newPasswordError,
  type FieldErrors,
} from "@/lib/validation";
import { ApiError } from "@/services/api-client";

export function RegisterForm() {
  const { signUp } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({ displayName: "", email: "", password: "", confirm: "" });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const update = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next: FieldErrors = {
      displayName: displayNameError(form.displayName),
      email: emailError(form.email),
      password: newPasswordError(form.password, form.email),
      confirm: form.confirm === form.password ? undefined : "Passwords do not match.",
    };
    setErrors(next);
    setFormError(null);
    if (hasErrors(next)) return;
    setPending(true);
    try {
      await signUp(form.email.trim(), form.password, form.displayName.trim());
      router.replace("/profile/setup");
    } catch (error) {
      if (error instanceof ApiError) {
        const fields = error.fieldErrors();
        setErrors({
          displayName: fields.display_name,
          email: fields.email ?? (error.code === "email_taken" ? error.message : undefined),
          password: fields.password,
        });
        setFormError(
          error.status === 429
            ? "Too many sign-up attempts from this network. Please try again later."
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
    <form noValidate onSubmit={onSubmit} className="space-y-4" aria-label="Create account">
      <FormError message={formError} />
      <TextField
        id="displayName"
        label="Display name"
        autoComplete="nickname"
        value={form.displayName}
        onChange={update("displayName")}
        error={errors.displayName}
        hint="Shown with your reviews. You can use a nickname."
        required
      />
      <TextField
        id="email"
        label="Email"
        type="email"
        autoComplete="email"
        inputMode="email"
        value={form.email}
        onChange={update("email")}
        error={errors.email}
        hint="Use your du.ac.bd address to get the Verified DU email badge; any other address works too. We send a link to confirm you own it."
        required
      />
      <TextField
        id="password"
        label="Password"
        type="password"
        autoComplete="new-password"
        value={form.password}
        onChange={update("password")}
        error={errors.password}
        hint={`At least ${PASSWORD_MIN} characters. A passphrase is easiest to remember.`}
        required
      />
      <TextField
        id="confirm"
        label="Confirm password"
        type="password"
        autoComplete="new-password"
        value={form.confirm}
        onChange={update("confirm")}
        error={errors.confirm}
        required
      />
      <SubmitButton pending={pending} pendingLabel="Creating account…" className="w-full">
        Create account
      </SubmitButton>
      <p className="text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link href="/login" className="font-medium text-primary underline-offset-4 hover:underline">
          Sign in
        </Link>
      </p>
    </form>
  );
}
