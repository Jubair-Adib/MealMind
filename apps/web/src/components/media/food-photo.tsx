import Image from "next/image";
import { FOOD_IMAGES, type FoodImageKey } from "@/lib/food-images";
import { cn } from "@/lib/utils";

/**
 * A licensed dish/context photograph with a consistent treatment (6 px radius, no filters)
 * and an optional visible credit. Never used to depict a specific listed place.
 */
export function FoodPhoto({
  image,
  className,
  sizes = "(min-width: 1024px) 50vw, 100vw",
  priority = false,
  credit = false,
  large = false,
}: {
  image: FoodImageKey;
  className?: string;
  sizes?: string;
  priority?: boolean;
  credit?: boolean;
  large?: boolean;
}) {
  const img = FOOD_IMAGES[image];
  return (
    <figure className={cn("relative overflow-hidden rounded-md bg-muted", className)}>
      <Image
        src={large ? img.srcLarge : img.src}
        alt={img.alt}
        fill
        sizes={sizes}
        priority={priority}
        className="object-cover"
        style={{ objectPosition: img.objectPosition }}
      />
      {credit ? (
        <figcaption className="absolute right-1.5 bottom-1.5 max-w-[90%] rounded-sm bg-ink/75 px-1.5 py-0.5 text-[11px] leading-tight text-white">
          {img.title}. Photo: {img.credit.author}, {img.credit.license}
        </figcaption>
      ) : null}
    </figure>
  );
}
