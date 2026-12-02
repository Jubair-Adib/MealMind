"use client";

import { LogOut, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button, buttonVariants } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";

export function UserNav() {
  const { status, me, signOut } = useAuth();
  const router = useRouter();

  if (status === "loading") return <span className="h-10 w-24" aria-hidden="true" />;
  if (!me) {
    return (
      <nav aria-label="Account" className="flex items-center gap-1">
        <Link href="/login" className={buttonVariants({ variant: "ghost", className: "h-10" })}>
          Sign in
        </Link>
        <Link href="/register" className={buttonVariants({ className: "h-10" })}>
          Register
        </Link>
      </nav>
    );
  }
  const staff = me.user.role === "admin" || me.user.role === "moderator";
  const name = me.profile?.display_name ?? "Account";
  return (
    <nav aria-label="Account" className="flex items-center gap-1">
      <Link
        href="/account/reviews"
        className={buttonVariants({
          variant: "ghost",
          className: "h-10 px-3 max-md:hidden",
        })}
      >
        My reviews
      </Link>
      {staff ? (
        <Link
          href="/admin"
          className={buttonVariants({ variant: "ghost", className: "h-10 px-2 sm:px-3" })}
        >
          Manage
        </Link>
      ) : null}
      <Link
        href="/account"
        aria-label={`Account: ${name}`}
        className={buttonVariants({ variant: "ghost", className: "h-10 max-w-36 px-2 sm:px-3" })}
      >
        <UserRound className="size-4 sm:hidden" aria-hidden="true" />
        <span className="hidden truncate sm:inline">{name}</span>
      </Link>
      <Button
        type="button"
        variant="outline"
        className="h-10 px-2 sm:px-3"
        aria-label="Sign out"
        onClick={async () => {
          await signOut().catch(() => undefined);
          router.replace("/");
        }}
      >
        <LogOut className="size-4 sm:hidden" aria-hidden="true" />
        <span className="hidden sm:inline">Sign out</span>
      </Button>
    </nav>
  );
}
