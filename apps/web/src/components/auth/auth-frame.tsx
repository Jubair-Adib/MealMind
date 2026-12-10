import { BadgeCheck, Bookmark, CalendarCheck, MessageSquareText } from "lucide-react";
import type { ReactNode } from "react";
import { FoodPhoto } from "@/components/media/food-photo";

/** What an account actually unlocks in MealMind (every item is an existing feature). */
const ACCOUNT_FEATURES = [
  { icon: Bookmark, text: "Save places and keep your recommendation preferences" },
  { icon: CalendarCheck, text: "Plan meals at canteens for the coming week" },
  { icon: MessageSquareText, text: "Rate places you have visited in about 30 seconds" },
  {
    icon: BadgeCheck,
    text: "Confirm a du.ac.bd address to show a Verified DU email badge. No ID card needed",
  },
];

/**
 * Shared frame for sign-in and registration: the form on a quiet canvas, and from lg a photo
 * panel that says what an account is for. Fills the space between header and footer.
 */
export function AuthFrame({
  title,
  description,
  children,
}: {
  title: string;
  description: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="mx-auto grid w-full max-w-(--container) flex-1 grid-cols-[minmax(0,1fr)] gap-10 px-4 py-10 sm:py-14 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-center lg:gap-16">
      <div className="mx-auto w-full max-w-md lg:mx-0 lg:justify-self-end">
        <h1 className="text-page-title">{title}</h1>
        <div className="mt-3 text-[1.0625rem] leading-relaxed text-muted-foreground">
          {description}
        </div>
        <div className="surface mt-8 p-6 sm:p-7 [&_button[type=submit]]:w-full">{children}</div>
      </div>
      <aside
        aria-label="What an account is for"
        className="relative hidden overflow-hidden rounded-(--radius-surface) lg:block"
      >
        <FoodPhoto
          image="tea-singara"
          large
          sizes="560px"
          className="aspect-[4/5] max-h-[38rem] w-full"
        />
        <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-brand via-brand/85 to-transparent p-7 pt-24 text-white">
          <p className="font-display text-2xl leading-tight font-bold">
            Your campus food, remembered.
          </p>
          <ul className="mt-4 space-y-2.5 text-sm text-white/90">
            {ACCOUNT_FEATURES.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-start gap-2.5">
                <Icon className="mt-0.5 size-4 shrink-0 text-ticket" aria-hidden="true" />
                <span>{text}</span>
              </li>
            ))}
          </ul>
        </div>
      </aside>
    </div>
  );
}
