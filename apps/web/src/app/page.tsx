import {
  Activity,
  Compass,
  HeartPulse,
  Map,
  MessageCircleQuestion,
  Scale,
  School,
  Search,
  Sparkles,
  UsersRound,
  Utensils,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { BrandLockup } from "@/components/brand/logo";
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
  { href: "/places?category=canteen", label: "Canteens", icon: Utensils },
  { href: "/places?category=hall-dining", label: "Hall dining", icon: Utensils },
  { href: "/places?category=tong-shop", label: "Tong stalls", icon: Compass },
  { href: "/places?category=street-food", label: "Street food", icon: Sparkles },
  { href: "/places?category=cafe", label: "Cafés", icon: Compass },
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
  { q: "singara", label: "Singara & cha", image: "tea-singara" },
  { q: "paratha", label: "Paratha", image: "paratha" },
  { q: "fish curry", label: "Rice & fish", image: "fish-curry-rice" },
];

const SIGNALS = [
  {
    title: "Your budget is a hard limit",
    text: "Only places with a confirmed item at or under your taka limit appear. Unknown prices never count as cheap.",
  },
  {
    title: "Walking time is an estimate",
    text: "Calculated from your hall or campus landmark using straight-line distance unless a walking route is available.",
  },
  {
    title: "Every rating shows its count",
    text: "Taste, food quality, hygiene, environment, and value from students with sample counts clearly displayed.",
  },
  {
    title: "Defaults from 51 DU students",
    text: "When you haven't set custom sliders, MealMind weights price, distance, and quality from our campus survey.",
  },
  {
    title: "Hygiene is student impressions",
    text: "Combined with checklist observations — never presented as an official food-safety certificate.",
  },
];

export default function HomePage() {
  return (
    <div className="flex flex-1 flex-col">
      <section
        aria-labelledby="home-title"
        className="relative overflow-hidden border-b bg-gradient-to-br from-[#e5f3ee] via-card to-[#fff1e3] dark:from-[#0a2b24] dark:via-card dark:to-[#24160b]"
      >
        <div className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-10 sm:py-14 lg:grid-cols-12 lg:items-center lg:gap-12">
          <div className="space-y-6 lg:col-span-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-primary/15 bg-card/90 px-3.5 py-1.5 shadow-2xs">
              <BrandLockup className="[&_p]:mt-0 [&_p]:text-[0.72rem] [&>span]:text-base sm:[&>span]:text-lg" />
            </div>
            <h1
              id="home-title"
              className="max-w-xl text-[2.3rem] leading-[1.06] font-extrabold tracking-tight sm:text-5xl lg:text-[3.4rem]"
            >
              Eat well near campus, on a student budget
            </h1>
            <p className="max-w-lg text-base leading-relaxed text-muted-foreground sm:text-lg">
              Discover canteens, hall dining rooms, tong stalls, and eateries around TSC, Curzon
              Hall, Nilkhet, Palashi, and Shahbagh with verified taka prices and walking estimates.
            </p>
            <form
              action="/places"
              role="search"
              className="flex max-w-xl items-center gap-2 rounded-xl border bg-card p-1.5 shadow-sm focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/25"
            >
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
                  placeholder="Khichuri, malai cha, beef tehari, a canteen…"
                  className="h-11 w-full rounded-lg bg-transparent pr-3 pl-11 text-base outline-none placeholder:text-muted-foreground"
                />
              </div>
              <button
                type="submit"
                className={buttonVariants({
                  className:
                    "h-11 rounded-lg bg-[#ea6c00] px-6 text-base text-white hover:bg-[#d46000]",
                })}
              >
                Search
              </button>
            </form>
            <nav aria-label="Browse by budget" className="space-y-4">
              <ul className="flex flex-wrap gap-2">
                {BUDGETS.map((b) => (
                  <li key={b.href}>
                    <Link
                      href={b.href}
                      className="ticket text-[0.92rem] shadow-2xs transition-transform duration-150 hover:-translate-y-0.5 focus-visible:outline-offset-4"
                    >
                      {b.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
          </div>
          <div className="lg:col-span-6">
            <div className="relative overflow-hidden rounded-2xl border bg-card p-2 shadow-lg">
              <FoodPhoto
                image="curzon-hall"
                large
                priority
                credit
                sizes="(min-width: 1024px) 560px, 100vw"
                className="aspect-[4/3] rounded-xl"
              />
              <div className="mt-2 grid grid-cols-3 gap-2 rounded-xl bg-muted/60 p-2.5 text-center text-xs sm:text-sm">
                <div>
                  <p className="font-display text-lg font-bold text-foreground sm:text-xl">80+</p>
                  <p className="text-muted-foreground">DU-area spots</p>
                </div>
                <div className="border-x border-border">
                  <p className="font-display text-lg font-bold text-[#c45d00] sm:text-xl">
                    ৳10 – ৳220
                  </p>
                  <p className="text-muted-foreground">Student pricing</p>
                </div>
                <div>
                  <p className="font-display text-lg font-bold text-teal sm:text-xl">12 Hubs</p>
                  <p className="text-muted-foreground">Campus &amp; halls</p>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="border-t bg-card/80 backdrop-blur-xs">
          <nav
            aria-label="Browse by place"
            className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-2 px-4 py-3.5"
          >
            <h2 className="mr-1 font-sans text-sm font-semibold text-muted-foreground">
              Browse by place
            </h2>
            {PLACE_TYPES.map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                className="inline-flex items-center gap-1.5 rounded-full border bg-card px-3 py-1.5 text-xs font-semibold text-foreground shadow-2xs transition-colors hover:border-teal/50 hover:bg-muted/60 hover:text-teal sm:text-sm"
              >
                <Icon className="size-3.5 text-[#ea6c00]" aria-hidden="true" />
                {label}
              </Link>
            ))}
          </nav>
        </div>
      </section>

      <section aria-labelledby="dishes-title" className="mx-auto w-full max-w-6xl px-4 pt-12">
        <div className="flex items-end justify-between gap-4">
          <div>
            <h2 id="dishes-title" className="text-2xl font-bold tracking-tight sm:text-3xl">
              What are you hungry for?
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Jump straight to popular Dhaka University dishes and tea-stall favourites
            </p>
          </div>
          <Link
            href="/places"
            className="hidden text-sm font-semibold text-teal underline-offset-4 hover:underline sm:inline-block"
          >
            Browse all menus
          </Link>
        </div>
        <ul
          className="rail -mx-4 mt-5 flex scroll-px-4 gap-4 overflow-x-auto px-4 pb-2 lg:mx-0 lg:grid lg:grid-cols-4 lg:overflow-visible lg:px-0"
          aria-label="Dish searches"
        >
          {DISHES.map((d) => (
            <li key={d.q} className="w-44 shrink-0 lg:w-auto">
              <Link
                href={`/places?q=${encodeURIComponent(d.q)}`}
                className="group block overflow-hidden rounded-xl border bg-card p-2 shadow-xs transition-all duration-200 hover:-translate-y-0.5 hover:border-teal/40 hover:shadow-md focus-visible:outline-offset-4"
              >
                <FoodPhoto
                  image={d.image}
                  sizes="(min-width: 1024px) 260px, 176px"
                  className="aspect-[4/3] rounded-lg transition-transform duration-300 group-hover:scale-[1.03]"
                />
                <div className="flex items-center justify-between px-1.5 pt-2.5 pb-1">
                  <span className="font-display text-lg leading-tight font-bold group-hover:text-teal">
                    {d.label}
                  </span>
                  <span className="text-xs font-medium text-muted-foreground">Explore</span>
                </div>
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

      <div className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-12 lg:grid-cols-12">
        <div className="rounded-2xl border bg-card p-5 shadow-xs sm:p-6 lg:col-span-7">
          <HomeTeaser />
          <div className="mt-6 flex flex-wrap gap-2.5">
            <Link href="/places" className={buttonVariants({ className: "h-11 px-6" })}>
              Explore places
            </Link>
            <Link
              href="/register"
              className={buttonVariants({ variant: "outline", className: "h-11 px-6" })}
            >
              Create a student account
            </Link>
          </div>
        </div>
        <section aria-labelledby="how-title" className="space-y-4 lg:col-span-5">
          <h2 id="how-title" className="text-2xl font-bold tracking-tight">
            How MealMind decides
          </h2>
          <dl className="space-y-3">
            {SIGNALS.map((s) => (
              <div key={s.title} className="rounded-xl border bg-card p-4 shadow-2xs">
                <dt className="font-semibold text-foreground">{s.title}</dt>
                <dd className="mt-1 text-sm leading-relaxed text-muted-foreground">{s.text}</dd>
              </div>
            ))}
          </dl>
          <div className="flex flex-wrap gap-4 pt-1">
            <Link
              href="/about/data"
              className="text-sm font-semibold text-teal underline underline-offset-4"
            >
              Read how data and ratings work
            </Link>
            <Link
              href="/about/survey"
              className="text-sm font-semibold text-teal underline underline-offset-4"
            >
              Survey results
            </Link>
          </div>
        </section>
      </div>

      <section aria-labelledby="system-status" className="mx-auto w-full max-w-6xl px-4 pb-6">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border bg-card px-4 py-3 shadow-2xs">
          <h2
            id="system-status"
            className="inline-flex items-center gap-1.5 font-sans text-sm font-semibold text-muted-foreground"
          >
            <Activity className="size-4 text-teal" aria-hidden="true" />
            System status
          </h2>
          <ApiStatus />
        </div>
      </section>
    </div>
  );
}
