"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { FormError } from "@/components/forms/fields";
import { Button, buttonVariants } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";
import { ApiError } from "@/services/api-client";
import { confirmEmailVerification } from "@/services/auth";

export function VerifyEmailForm() {
  const params = useSearchParams();
  const { status, refresh } = useAuth();
  const [token] = useState(() => params.get("token") ?? "");
  const [state, setState] = useState<"idle" | "pending" | "done">("idle");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Remove the single-use token from the address bar/history once read.
    if (params.get("token")) window.history.replaceState(null, "", "/verify-email");
  }, [params]);

  async function confirm() {
    setState("pending");
    setError(null);
    try {
      await confirmEmailVerification(token);
      setState("done");
      if (status === "authenticated") await refresh();
    } catch (e) {
      setState("idle");
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    }
  }

  if (!token) {
    return (
      <FormError message="This link is missing its confirmation code. Open the link from your email again." />
    );
  }
  if (state === "done") {
    return (
      <div role="status" className="space-y-4 text-sm">
        <p>Your email address is confirmed.</p>
        <Link href="/account" className={buttonVariants({ className: "h-10" })}>
          Go to your account
        </Link>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <FormError message={error} />
      <Button type="button" className="h-10" onClick={confirm} disabled={state === "pending"}>
        {state === "pending" ? "Confirming…" : "Confirm my email"}
      </Button>
    </div>
  );
}
