import { Footprints, Search, ShieldCheck, Star, Wallet } from "lucide-react";
import Link from "next/link";
import { HomeTeaser } from "@/components/recommendations/home-teaser";
import { ApiStatus } from "@/components/system/api-status";
import { buttonVariants } from "@/components/ui/button";

const QUICK_LINKS = [
  { href: "/places?budget=80", label: "Meals under Tk 80" },
  { href: "/places?category=canteen", label: "Canteens" },
  { href: "/places?category=hall-dining", label: "Hall dining" },
  { href: "/places?category=street-food", label: "Street food" },
  { href: "/places?category=cafe", label: "Cafés" },
  { href: "/places?view=map", label: "Map view" },
];

const POINTS = [
  {
    icon: Wallet,
    title: "Budget first",
    text: "Set a taka limit and see only places with a confirmed item you can afford — unknown prices never count.",
  },
  {
    icon: Footprints,
    title: "How far, honestly",
    text: "Pick your hall or area and get walking estimates, clearly labelled as estimates unless a real route is available.",
  },
  {
    icon: Star,
    title: "Ratings with counts",
    text: "Student ratings for taste, quality, hygiene, environment and value — always with how many people rated.",
  },
  {
    icon: ShieldCheck,
    title: "Moderated and transparent",
    text: "Reports go to moderators, verified DU students are marked, and hygiene is never shown as an official inspection.",
  },
];

export default function HomePage() {
  return (
    <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-12 px-4 py-10 sm:py-16">
      <section className="space-y-5" aria-labelledby="home-title">
        <p className="text-sm font-medium text-primary">For University of Dhaka students</p>
        <h1
          id="home-title"
          className="max-w-3xl text-3xl font-semibold tracking-tight text-balance sm:text-5xl"
        >
          Eat well near campus, on a student budget
        </h1>
        <p className="max-w-2xl text-base text-muted-foreground sm:text-lg">
          Compare canteens, hall dining, cafés, tong shops and street food around TSC, Nilkhet,
          Palashi and Shahbagh — with prices in taka, walking estimates and honest student ratings.
        </p>
        <form action="/places" role="search" className="flex max-w-xl gap-2">
          <label htmlFor="home-q" className="sr-only">
            Search places or dishes
          </label>
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              id="home-q"
              name="q"
              type="search"
              maxLength={100}
              placeholder="Khichuri, fuchka, biryani…"
              className="h-12 w-full rounded-lg border border-input bg-card pr-3 pl-9 text-base shadow-xs outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
            />
          </div>
          <button type="submit" className={buttonVariants({ className: "h-12 px-5" })}>
            Search
          </button>
        </form>
        <nav aria-label="Quick searches" className="flex flex-wrap gap-2">
          {QUICK_LINKS.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className="inline-flex h-9 items-center rounded-full border border-input bg-card px-3.5 text-sm transition-colors hover:border-primary hover:text-primary focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
            >
              {l.label}
            </Link>
          ))}
        </nav>
      </section>

      <HomeTeaser />

      <section aria-labelledby="how-title" className="space-y-6">
        <h2 id="how-title" className="text-lg font-semibold">
          How MealMind helps
        </h2>
        <ul className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
          {POINTS.map(({ icon: Icon, title, text }) => (
            <li key={title} className="flex gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-accent text-accent-foreground">
                <Icon className="size-5" aria-hidden="true" />
              </span>
              <div>
                <p className="font-medium">{title}</p>
                <p className="mt-0.5 text-sm text-muted-foreground">{text}</p>
              </div>
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap gap-2">
          <Link href="/places" className={buttonVariants({ className: "h-11 px-5" })}>
            Explore places
          </Link>
          <Link
            href="/register"
            className={buttonVariants({ variant: "outline", className: "h-11 px-5" })}
          >
            Create a student account
          </Link>
        </div>
      </section>

      <section aria-labelledby="system-status" className="border-t pt-6">
        <h2 id="system-status" className="mb-2 text-sm font-medium text-muted-foreground">
          System status
        </h2>
        <ApiStatus />
      </section>
    </div>
  );
}
