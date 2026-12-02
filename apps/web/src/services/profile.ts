import { apiFetch } from "@/services/api-client";
import type { AcademicUnit, Profile, ProfileUpdate, ResidentialHall } from "@/types/api";

export const getProfile = () => apiFetch<Profile>("/profile");
export const updateProfile = (update: ProfileUpdate) =>
  apiFetch<Profile>("/profile", { method: "PUT", json: update });

export const listAcademicUnits = () => apiFetch<AcademicUnit[]>("/reference/academic-units");
export const listResidentialHalls = () =>
  apiFetch<ResidentialHall[]>("/reference/residential-halls");
