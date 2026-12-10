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
import { FoodPhoto } from "@/components/media/food-photo";
import { TodaysSlip } from "@/components/recommendations/todays-slip";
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
        className="relative overflow-hidden border-b bg-gradient-to-b from-hero-from to-background"
      >
        <div className="mx-auto grid w-full max-w-(--container) grid-cols-[minmax(0,1fr)] gap-12 px-4 pt-10 pb-12 sm:pt-16 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:items-center lg:gap-14 lg:pb-16">
          <div className="min-w-0 space-y-7">
            <h1
              id="home-title"
              className="max-w-[13ch] font-display text-[2.6rem] leading-[1.02] font-extrabold tracking-[-0.03em] sm:text-6xl lg:text-[4.1rem]"
            >
              Eat well near campus, on a student budget
            </h1>
            <p className="max-w-[34rem] text-[1.0625rem] leading-relaxed text-muted-foreground sm:text-lg">
              Canteens, hall dining rooms, tong stalls and eateries around TSC, Curzon Hall,
              Nilkhet, Palashi and Shahbagh, with dated taka prices and walking estimates.
            </p>
            <form
              action="/places"
              role="search"
              className="flex max-w-xl items-center gap-2 rounded-2xl border bg-card p-1.5 shadow-[0_10px_30px_-18px_rgb(13_59_49/0.5)] transition-shadow focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/25"
            >
              <label htmlFor="home-q" className="sr-only">
                Search places or dishes
              </label>
              <div className="relative min-w-0 flex-1">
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
                  className="h-12 w-full rounded-xl bg-transparent pr-3 pl-11 text-base outline-none placeholder:text-muted-foreground"
                />
              </div>
              <button
                type="submit"
                className={buttonVariants({ size: "lg", className: "rounded-xl px-6" })}
              >
                Search
              </button>
            </form>
            <nav aria-label="Browse by budget">
              <ul className="flex flex-wrap gap-2.5">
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
            </nav>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
              <Link href="/places" className={buttonVariants({ variant: "outline" })}>
                Explore places
              </Link>
              <p className="text-sm text-muted-foreground">
                New here?{" "}
                <Link
                  href="/register"
                  className="font-semibold text-teal underline underline-offset-4"
                >
                  Create a student account
                </Link>{" "}
                to save places, plan meals and write reviews.
              </p>
            </div>
          </div>

          <div className="relative mx-auto w-full max-w-xl min-w-0 lg:mx-0 lg:pb-14">
            <FoodPhoto
              image="curzon-hall"
              large
              priority
              credit
              sizes="(min-width: 1024px) 560px, 100vw"
              className="aspect-[4/3] rounded-(--radius-surface) ring-1 ring-black/5 lg:aspect-[5/4]"
            />
            <div className="relative -mt-14 px-3 sm:px-8 lg:absolute lg:-bottom-6 lg:-left-12 lg:mt-0 lg:w-[22rem] lg:px-0">
              <TodaysSlip />
            </div>
          </div>
        </div>

        <div className="border-t bg-card/70">
          <nav
            aria-label="Browse by place"
            className="rail mx-auto flex w-full max-w-(--container) scroll-px-4 items-center gap-2 overflow-x-auto px-4 py-3.5"
          >
            <h2 className="mr-1 shrink-0 font-sans text-sm font-semibold text-muted-foreground">
              Browse by place
            </h2>
            {PLACE_TYPES.map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-full border bg-card px-3.5 py-2 text-sm font-semibold text-foreground transition-colors hover:border-teal/50 hover:text-teal"
              >
                <Icon className="size-4 text-brand-accent" aria-hidden="true" />
                {label}
              </Link>
            ))}
          </nav>
        </div>
      </section>

      <section
        aria-labelledby="dishes-title"
        className="mx-auto w-full max-w-(--container) px-4 pt-16"
      >
        <div className="flex items-end justify-between gap-4">
          <div className="space-y-1.5">
            <h2 id="dishes-title" className="text-section-title">
              What are you hungry for?
            </h2>
            <p className="text-muted-foreground">
              Each dish opens a search across every listed menu.
            </p>
          </div>
          <Link
            href="/places"
            className="hidden shrink-0 text-sm font-semibold text-teal underline-offset-4 hover:underline sm:inline-block"
          >
            Browse all menus
          </Link>
        </div>
        <ul
          className="rail -mx-4 mt-6 flex scroll-px-4 gap-4 overflow-x-auto px-4 pb-2 lg:mx-0 lg:grid lg:grid-cols-4 lg:gap-5 lg:overflow-visible lg:px-0"
          aria-label="Dish searches"
        >
          {DISHES.map((d) => (
            <li key={d.q} className="w-44 shrink-0 lg:w-auto">
              <Link
                href={`/places?q=${encodeURIComponent(d.q)}`}
                className="group block focus-visible:outline-offset-4"
              >
                <FoodPhoto
                  image={d.image}
                  sizes="(min-width: 1024px) 260px, 176px"
                  className="aspect-[4/3] rounded-(--radius-surface) ring-1 ring-black/5 transition-transform duration-300 group-hover:scale-[1.02]"
                />
                <span className="mt-2.5 block font-display text-lg leading-tight font-bold group-hover:text-teal">
                  {d.label}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section
        aria-labelledby="tools-title"
        className="mx-auto w-full max-w-(--container) px-4 pt-16"
      >
        <div className="space-y-1.5">
          <h2 id="tools-title" className="text-section-title">
            More ways to find your next meal
          </h2>
          <p className="text-muted-foreground">Compare options, check what fits, or make a plan.</p>
        </div>
        <div className="mt-6 grid gap-x-10 gap-y-8 md:grid-cols-2">
          {[
            { title: "Discover", tools: DISCOVERY_TOOLS },
            { title: "Plan", tools: PLANNING_TOOLS },
          ].map(({ title, tools }) => (
            <div key={title}>
              <h3 className="font-display text-lg font-bold">{title}</h3>
              <nav aria-label={`${title} tools`}>
                <ul className="surface mt-3 divide-y overflow-hidden">
                  {tools.map(({ href, label, description, icon: Icon }) => (
                    <li key={href}>
                      <Link
                        href={href}
                        className="group flex min-h-17 items-center gap-3.5 px-4 py-3.5 transition-colors hover:bg-muted/60 focus-visible:bg-muted/60 focus-visible:outline-none"
                      >
                        <span className="flex size-10 shrink-0 items-center justify-center rounded-(--radius-control) bg-secondary text-teal">
                          <Icon className="size-5" aria-hidden="true" />
                        </span>
                        <span className="min-w-0">
                          <span className="block font-semibold text-foreground group-hover:text-teal">
                            {label}
                          </span>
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

      <section
        aria-labelledby="how-title"
        className="mx-auto grid w-full max-w-(--container) gap-8 px-4 pt-16 pb-14 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:gap-14"
      >
        <div className="space-y-4">
          <h2 id="how-title" className="text-section-title">
            How MealMind decides
          </h2>
          <p className="max-w-md text-muted-foreground">
            Every number on MealMind says where it came from. These rules hold on every page.
          </p>
          <div className="flex flex-wrap gap-x-5 gap-y-2">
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
        </div>
        <dl className="divide-y border-y">
          {SIGNALS.map((s) => (
            <div
              key={s.title}
              className="grid gap-1 py-4 sm:grid-cols-[14rem_minmax(0,1fr)] sm:gap-6"
            >
              <dt className="font-semibold text-foreground">{s.title}</dt>
              <dd className="text-sm leading-relaxed text-muted-foreground">{s.text}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section
        aria-labelledby="system-status"
        className="mx-auto w-full max-w-(--container) px-4 pb-8"
      >
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t pt-4 text-sm">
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
