import type { Metadata } from "next";
import { FoodPhoto } from "@/components/media/food-photo";
import { FOOD_IMAGES, type FoodImageKey } from "@/lib/food-images";
import { PageHeader } from "@/components/layout/page-shell";

export const metadata: Metadata = {
  title: "Photo and font credits",
  description: "Licences and authors of the photographs, typefaces and map data used in MealMind.",
};

const FONTS = [
  {
    name: "Baloo Da 2",
    role: "Headings, place names and taka amounts",
    authors: "The Baloo 2 Project Authors (Ek Type)",
    licence: "/fonts/baloo-da-2-OFL.txt",
  },
  {
    name: "Hind Siliguri",
    role: "Interface and body text, Bangla and Latin",
    authors: "Indian Type Foundry",
    licence: "/fonts/hind-siliguri-OFL.txt",
  },
];

export default function CreditsPage() {
  const images = Object.keys(FOOD_IMAGES) as FoodImageKey[];
  return (
    <div className="mx-auto w-full max-w-5xl flex-1 px-4 pt-8 pb-16 sm:pt-12">
      <PageHeader
        title={"Photo and font credits"}
        description={
          <>
            The photographs show Bangladeshi dishes and campus scenes in general. They never show a
            particular place listed in MealMind, so a photo is not evidence about any place. They
            are shared under Creative Commons licences; our resized copies are under the same
            licence.
          </>
        }
      />

      <section aria-labelledby="photos-title" className="mt-8">
        <h2 id="photos-title" className="text-2xl font-bold">
          Photographs (Wikimedia Commons)
        </h2>
        <ul className="mt-4 divide-y rounded-(--radius-surface) border bg-card">
          {images.map((key) => {
            const img = FOOD_IMAGES[key];
            return (
              <li key={key} className="flex gap-4 p-4">
                <FoodPhoto
                  image={key}
                  sizes="96px"
                  className="aspect-square w-20 shrink-0 sm:w-24"
                />
                <div className="min-w-0 text-sm">
                  <p className="font-display text-lg font-bold">{img.title}</p>
                  <p className="text-muted-foreground">{img.alt}</p>
                  <p className="mt-1">
                    By {img.credit.author}, licensed{" "}
                    <a
                      href={img.credit.licenseUrl}
                      className="font-medium text-teal underline underline-offset-4"
                      rel="license noopener noreferrer"
                      target="_blank"
                    >
                      {img.credit.license}
                    </a>
                    .{" "}
                    <a
                      href={img.credit.source}
                      className="font-medium text-teal underline underline-offset-4"
                      rel="noopener noreferrer"
                      target="_blank"
                    >
                      Original file
                    </a>
                    . Resized for the web.
                  </p>
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      <section aria-labelledby="fonts-title" className="mt-10">
        <h2 id="fonts-title" className="text-2xl font-bold">
          Typefaces
        </h2>
        <ul className="mt-4 divide-y rounded-(--radius-surface) border bg-card">
          {FONTS.map((f) => (
            <li key={f.name} className="p-4 text-sm">
              <p className="font-display text-lg font-bold">{f.name}</p>
              <p className="text-muted-foreground">{f.role}</p>
              <p className="mt-1">
                By {f.authors}. SIL Open Font License 1.1 (
                <a href={f.licence} className="font-medium text-teal underline underline-offset-4">
                  licence text
                </a>
                ), served from MealMind itself.
              </p>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="maps-title" className="mt-10">
        <h2 id="maps-title" className="text-2xl font-bold">
          Maps
        </h2>
        <p className="mt-2 text-sm">
          Map data © OpenStreetMap contributors, available under the Open Database License. Map
          backgrounds load only after you choose “Show map”.
        </p>
      </section>
    </div>
  );
}
