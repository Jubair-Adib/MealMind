"use client";

import { LoaderCircle, ShieldAlert } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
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
      <div role="alert" className="flex items-start gap-2 p-6 text-sm text-destructive">
        <ShieldAlert className="mt-0.5 size-4" aria-hidden="true" />
        You do not have permission to view this page.
      </div>
    );
  }
  return <>{children}</>;
}
