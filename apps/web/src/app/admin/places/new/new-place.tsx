"use client";

import { useRouter } from "next/navigation";
import { PlaceForm } from "@/components/admin/place-form";
import { createPlace } from "@/services/admin-catalog";

export function NewPlace() {
  const router = useRouter();
  return (
    <PlaceForm
      submitLabel="Create draft"
      onSubmit={async (input) => {
        const place = await createPlace(input);
        router.push(`/admin/places/${place.id}`);
      }}
    />
  );
}
