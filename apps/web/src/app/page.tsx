import {
  HeartPulse,
  Map,
  MessageCircleQuestion,
  Scale,
  School,
  Search,
  UsersRound,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { FoodPhoto } from "@/components/media/food-photo";
import { HomeTeaser } from "@/components/recommendations/home-teaser";
import { ApiStatus } from "@/components/system/api-status";
import { buttonVariants } from "@/components/ui/button";
import type { FoodImageKey } from "@/lib/food-images";

const BUDGETS = [
  { href: "/places?budget=50", label: "Under Tk 50" },
  { href: "/places?budget=80", label: "Meals under Tk 80" },
  { href: "/places?budget=120", label: "Under Tk 120" },
  { href: "/combo", label: "Build a meal for Tk 100" },
];

const PLACE_TYPES = [
  { href: "/places?category=canteen", label: "Canteens" },
  { href: "/places?category=hall-dining", label: "Hall dining" },
  { href: "/places?category=tong-shop", label: "Tong stalls" },
  { href: "/places?category=street-food", label: "Street food" },
  { href: "/places?category=cafe", label: "Cafés" },
];

const DISCOVERY_TOOLS = [
  {
    href: "/places?view=map",
    label: "Map view",
    description: "See places around campus",
    icon: Map,
  },
  {
    href: "/compare",
    label: "Compare places",
    description: "Check prices, ratings and distance side by side",
    icon: Scale,
  },
  {
    href: "/healthy",
    label: "Healthy food",
    description: "Browse menu nutrition information",
    icon: HeartPulse,
  },
  {
    href: "/crowd",
    label: "Crowd now",
    description: "See recent crowd and wait-time reports",
    icon: UsersRound,
  },
];

const PLANNING_TOOLS = [
  {
    href: "/campus",
    label: "Campus picks",
    description: "Explore picks by hall and department",
    icon: School,
  },
  {
    href: "/budget",
    label: "Budget planner",
    description: "Plan spending across your meals",
    icon: Wallet,
  },
  {
    href: "/assistant",
    label: "Ask MealMind",
    description: "Find options by describing what you need",
    icon: MessageCircleQuestion,
  },
];

/** Dishes students search for; each tile runs a real dish search. */
const DISHES: { q: string; label: string; image: FoodImageKey }[] = [
  { q: "chotpoti", label: "Chotpoti", image: "chotpoti" },
  { q: "fuchka", label: "Fuchka", image: "fuchka" },
  { q: "khichuri", label: "Khichuri", image: "khichuri" },
  { q: "tehari", label: "Tehari", image: "tehari" },
  { q: "kacchi", label: "Kacchi biryani", image: "kacchi-biryani" },
  { q: "singara", label: "Singara and cha", image: "tea-singara" },
  { q: "paratha", label: "Paratha", image: "paratha" },
  { q: "fish curry", label: "Rice and fish", image: "fish-curry-rice" },
];

const SIGNALS = [
  {
    title: "Your budget is a hard limit",
    text: "Only places with a confirmed item at or under your taka limit appear. Unknown prices never count as cheap.",
  },
  {
    title: "Walking time is an estimate",
    text: "From your hall or area, using straight-line distance unless a real walking route is available.",
  },
  {
    title: "Every rating shows its count",
    text: "Taste, quality, hygiene, environment and value from students, with how many rated. Few ratings are pulled toward typical.",
  },
  {
    title: "Defaults from 51 DU students",
    text: "Without your own settings, price, distance, quality, hygiene, environment and reviews are weighted the way surveyed students rated them.",
  },
  {
    title: "Hygiene is student impressions",
    text: "Plus our team's checklist visits. It is never an official food-safety inspection.",
  },
];

export default function HomePage() {
  return (
    <div className="flex flex-1 flex-col">
      <section aria-labelledby="home-title" className="border-b bg-card">
        <div className="mx-auto grid w-full max-w-6xl gap-8 px-4 py-8 sm:py-12 lg:grid-cols-12 lg:items-center lg:gap-12">
          <div className="space-y-6 lg:col-span-6">
            <h1
              id="home-title"
              className="max-w-xl text-[2.35rem] leading-[1.05] font-bold sm:text-6xl"
            >
              Eat well near campus, on a student budget
            </h1>
            <p className="max-w-lg text-lg text-muted-foreground">
              Canteens, hall dining, tong stalls and street food around TSC, Nilkhet, Palashi and
              Shahbagh. Prices in taka, honest walking estimates, and what other DU students
              thought.
            </p>
            <form action="/places" role="search" className="flex max-w-xl gap-2">
              <label htmlFor="home-q" className="sr-only">
                Search places or dishes
              </label>
              <div className="relative flex-1">
                <Search
                  className="pointer-events-none absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-muted-foreground"
                  aria-hidden="true"
                />
                <input
                  id="home-q"
                  name="q"
                  type="search"
                  maxLength={100}
                  placeholder="Khichuri, fuchka, a canteen…"
                  className="h-13 w-full rounded-md border-2 border-ink bg-card pr-3 pl-11 text-base outline-none placeholder:text-muted-foreground focus-visible:ring-4 focus-visible:ring-ring/40"
                />
              </div>
              <button
                type="submit"
                className={buttonVariants({ className: "h-13 px-6 text-base" })}
              >
                Search
              </button>
            </form>
            <nav aria-label="Browse by budget and place" className="space-y-4">
              <ul className="flex flex-wrap gap-2">
                {BUDGETS.map((b) => (
                  <li key={b.href}>
                    <Link
                      href={b.href}
                      className="ticket text-[0.95rem] transition-transform duration-150 hover:-translate-y-0.5 focus-visible:outline-offset-4"
                    >
                      {b.label}
                    </Link>
                  </li>
                ))}
              </ul>
              <div>
                <h2 className="text-sm font-semibold text-muted-foreground">Browse by place</h2>
                <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-[0.95rem]">
                  {PLACE_TYPES.map((placeType) => (
                    <li key={placeType.href}>
                      <Link
                        href={placeType.href}
                        className="font-medium text-teal underline decoration-teal/30 underline-offset-4 hover:decoration-teal"
                      >
                        {placeType.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            </nav>
          </div>
          <FoodPhoto
            image="curzon-hall"
            large
            priority
            credit
            sizes="(min-width: 1024px) 560px, 100vw"
            className="aspect-[4/3] lg:col-span-6"
          />
        </div>
      </section>

      <section aria-labelledby="dishes-title" className="mx-auto w-full max-w-6xl px-4 pt-10">
        <div className="flex items-end justify-between gap-4">
          <h2 id="dishes-title" className="text-2xl font-bold">
            What are you hungry for?
          </h2>
          <p className="hidden text-sm text-muted-foreground sm:block">
            Searches dish names on every menu
          </p>
        </div>
        <ul
          className="rail -mx-4 mt-4 flex scroll-px-4 gap-3 overflow-x-auto px-4 pb-2 lg:mx-0 lg:scroll-px-0 lg:px-0"
          aria-label="Dish searches"
        >
          {DISHES.map((d) => (
            <li key={d.q} className="w-40 shrink-0 sm:w-44">
              <Link
                href={`/places?q=${encodeURIComponent(d.q)}`}
                className="group block rounded-md focus-visible:outline-offset-4"
              >
                <FoodPhoto
                  image={d.image}
                  sizes="176px"
                  className="aspect-[4/5] transition-[filter] duration-200 group-hover:brightness-95"
                />
                <span className="mt-2 block font-display text-lg leading-tight font-bold group-hover:text-teal">
                  {d.label}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="tools-title" className="mx-auto w-full max-w-6xl px-4 pt-10">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <h2 id="tools-title" className="text-2xl font-bold">
            More ways to find your next meal
          </h2>
          <p className="text-sm text-muted-foreground">
            Compare options, check what fits, or make a plan.
          </p>
        </div>
        <div className="mt-4 grid gap-8 md:grid-cols-2">
          {[
            { title: "Discover", tools: DISCOVERY_TOOLS },
            { title: "Plan", tools: PLANNING_TOOLS },
          ].map(({ title, tools }) => (
            <div key={title}>
              <h3 className="text-lg font-bold">{title}</h3>
              <nav aria-label={`${title} tools`}>
                <ul className="mt-2 divide-y border-y bg-card">
                  {tools.map(({ href, label, description, icon: Icon }) => (
                    <li key={href}>
                      <Link
                        href={href}
                        className="flex min-h-17 items-center gap-3 px-3 py-3 transition-colors hover:bg-muted/60 focus-visible:bg-muted/60 focus-visible:outline-none"
                      >
                        <Icon className="size-5 shrink-0 text-teal" aria-hidden="true" />
                        <span className="min-w-0">
                          <span className="block font-semibold text-foreground">{label}</span>
                          <span className="block text-sm text-muted-foreground">{description}</span>
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </nav>
            </div>
          ))}
        </div>
      </section>

      <div className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-10 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <HomeTeaser />
          <div className="mt-6 flex flex-wrap gap-2">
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
        </div>
        <section aria-labelledby="how-title" className="lg:col-span-5">
          <h2 id="how-title" className="text-2xl font-bold">
            How MealMind decides
          </h2>
          <dl className="mt-4 divide-y border-y">
            {SIGNALS.map((s) => (
              <div key={s.title} className="py-3.5">
                <dt className="font-semibold">{s.title}</dt>
                <dd className="mt-0.5 text-sm text-muted-foreground">{s.text}</dd>
              </div>
            ))}
          </dl>
          <Link
            href="/about/data"
            className="mt-3 inline-block text-sm font-medium text-teal underline underline-offset-4"
          >
            Read how data and ratings work
          </Link>
          <Link
            href="/about/survey"
            className="mt-3 ml-4 inline-block text-sm font-medium text-teal underline underline-offset-4"
          >
            Survey results
          </Link>
        </section>
      </div>

      <section aria-labelledby="system-status" className="mx-auto w-full max-w-6xl px-4 pb-4">
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-t pt-4">
          <h2 id="system-status" className="font-sans text-sm font-semibold text-muted-foreground">
            System status
          </h2>
          <ApiStatus />
        </div>
      </section>
    </div>
  );
}
