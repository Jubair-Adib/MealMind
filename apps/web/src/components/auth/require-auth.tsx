"use client";

import { LoaderCircle, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { buttonVariants } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";
import type { UserRole } from "@/types/api";

/**
 * Client-side guard for protected pages. The API enforces authorization on every request;
 * this only decides what to render and redirects anonymous visitors to sign in.
 */
export function RequireAuth({ children, roles }: { children: ReactNode; roles?: UserRole[] }) {
  const { status, me } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (status === "anonymous") {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (status === "signed_out") {
      router.replace("/");
    }
  }, [status, router, pathname]);

  if (status !== "authenticated" || !me) {
    return (
      <p role="status" className="flex items-center gap-2 p-6 text-sm text-muted-foreground">
        <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
        {status === "loading" ? "Loading your account…" : "Redirecting…"}
      </p>
    );
  }
  if (roles && !roles.includes(me.user.role)) {
    return (
      <div
        role="alert"
        className="mx-auto my-8 max-w-md space-y-4 rounded-(--radius-surface) border bg-card p-6 text-center"
      >
        <div className="mx-auto flex size-10 items-center justify-center rounded-full bg-destructive/10 text-destructive">
          <ShieldAlert className="size-5" aria-hidden="true" />
        </div>
        <div className="space-y-1">
          <p className="font-semibold text-foreground">Access restricted</p>
          <p className="text-sm text-destructive">You do not have permission to view this page.</p>
        </div>
        <Link href="/" className={buttonVariants({ variant: "outline", size: "sm" })}>
          Return home
        </Link>
      </div>
    );
  }
  return <>{children}</>;
}
