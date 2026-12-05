"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/hooks/use-auth";

/** Canteen managers have only the canteen dashboard in Manage: send them there. */
export function ManagerRedirect() {
  const { me } = useAuth();
  const router = useRouter();
  const manager = me?.user.role === "canteen_manager";
  useEffect(() => {
    if (manager) router.replace("/admin/canteen-demand");
  }, [manager, router]);
  return null;
}
