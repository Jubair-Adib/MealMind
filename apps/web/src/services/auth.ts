import { apiFetch } from "@/services/api-client";
import type { Me, SessionInfo, User } from "@/types/api";

export const getMe = (signal?: AbortSignal) => apiFetch<Me>("/auth/me", { signal });

export const login = (email: string, password: string) =>
  apiFetch<Me>("/auth/login", { method: "POST", json: { email, password } });

export const register = (email: string, password: string, displayName: string) =>
  apiFetch<Me>("/auth/register", {
    method: "POST",
    json: { email, password, display_name: displayName },
  });

export const logout = () => apiFetch<void>("/auth/logout", { method: "POST" });
export const logoutAll = () => apiFetch<void>("/auth/logout-all", { method: "POST" });

export const listSessions = () => apiFetch<SessionInfo[]>("/auth/sessions");
export const revokeSession = (id: string) =>
  apiFetch<void>(`/auth/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });

export const changePassword = (currentPassword: string, newPassword: string) =>
  apiFetch<Me>("/auth/password", {
    method: "POST",
    json: { current_password: currentPassword, new_password: newPassword },
  });

export const requestEmailVerification = () =>
  apiFetch<{
    status: "sent" | "already_verified";
    delivery?: "email" | "dev_outbox" | "disabled" | null;
  }>("/auth/email-verification/request", {
    method: "POST",
  });

export const confirmEmailVerification = (token: string) =>
  apiFetch<User>("/auth/email-verification/confirm", { method: "POST", json: { token } });
