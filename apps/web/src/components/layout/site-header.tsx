import Link from "next/link";
import { UtensilsCrossed } from "lucide-react";
import { UserNav } from "@/components/layout/user-nav";
import { buttonVariants } from "@/components/ui/button";
import { publicConfig } from "@/lib/config";

export function SiteHeader() {
  return (
    <header className="border-b bg-background">
      <div className="mx-auto flex h-14 w-full max-w-5xl items-center justify-between gap-2 px-4">
        <div className="flex items-center gap-1 sm:gap-3">
          <Link
            href="/"
            className="flex items-center gap-2 font-semibold"
            aria-label={`${publicConfig.appName} home`}
          >
            <UtensilsCrossed className="size-5 text-primary" aria-hidden="true" />
            <span className="hidden min-[400px]:inline">{publicConfig.appName}</span>
          </Link>
          <nav aria-label="Main" className="flex items-center">
            <Link
              href="/places"
              className={buttonVariants({ variant: "ghost", className: "h-10 px-2 sm:px-3" })}
            >
              Explore
            </Link>
            <Link
              href="/recommendations"
              className={buttonVariants({ variant: "ghost", className: "h-10 px-3 max-sm:hidden" })}
            >
              For you
            </Link>
            <Link
              href="/places?view=map"
              className={buttonVariants({
                variant: "ghost",
                className: "h-10 px-3 max-sm:hidden",
              })}
            >
              Map
            </Link>
          </nav>
        </div>
        <UserNav />
      </div>
    </header>
  );
}
