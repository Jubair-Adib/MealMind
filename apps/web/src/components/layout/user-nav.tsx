"use client";

import { LogOut, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button, buttonVariants } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";
import { cn } from "@/lib/utils";

export function UserNav({ tone = "light" }: { tone?: "light" | "dark" }) {
  const { status, me, signOut } = useAuth();
  const router = useRouter();
  const ghost = cn(
    "h-9 px-2.5 sm:px-3",
    tone === "dark" && "text-white/85 hover:bg-white/10 hover:text-white",
  );

  if (status === "loading") return <span className="block h-9 w-24" aria-hidden="true" />;
  if (!me) {
    return (
      <nav aria-label="Account" className="flex items-center gap-1">
        <Link href="/login" className={buttonVariants({ variant: "ghost", className: ghost })}>
          Sign in
        </Link>
        <Link href="/register" className={buttonVariants({ className: "h-9 px-3.5" })}>
          Register
        </Link>
      </nav>
    );
  }
  const role = me.user.role;
  const staff = role === "admin" || role === "moderator" || role === "canteen_manager";
  // Canteen managers only have the canteen dashboard in Manage.
  const manageHref = role === "canteen_manager" ? "/admin/canteen-demand" : "/admin";
  const name = me.profile?.display_name ?? "Account";
  return (
    <nav aria-label="Account" className="flex items-center gap-0.5">
      {tone === "light" ? (
        <Link
          href="/account/reviews"
          className={buttonVariants({ variant: "ghost", className: cn(ghost, "max-md:hidden") })}
        >
          My reviews
        </Link>
      ) : null}
      {staff && tone === "light" ? (
        <Link href={manageHref} className={buttonVariants({ variant: "ghost", className: ghost })}>
          Manage
        </Link>
      ) : null}
      <Link
        href="/account"
        aria-label={`Account: ${name}`}
        className={buttonVariants({ variant: "ghost", className: cn(ghost, "max-w-40") })}
      >
        <span
          className={cn(
            "flex size-7 items-center justify-center rounded-full text-xs font-bold",
            tone === "dark" ? "bg-white/15" : "bg-accent text-accent-foreground",
          )}
          aria-hidden="true"
        >
          {(name.match(/[\p{L}\p{N}]/u)?.[0] ?? "").toUpperCase() || (
            <UserRound className="size-4" />
          )}
        </span>
        <span className="hidden truncate md:inline">{name}</span>
      </Link>
      <Button
        type="button"
        variant="ghost"
        className={ghost}
        aria-label="Sign out"
        title="Sign out"
        onClick={async () => {
          await signOut().catch(() => undefined);
          router.replace("/");
        }}
      >
        <LogOut className="size-4" aria-hidden="true" />
        <span className="hidden xl:inline">Sign out</span>
      </Button>
    </nav>
  );
}
