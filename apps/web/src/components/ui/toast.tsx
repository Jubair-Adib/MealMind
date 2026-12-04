"use client";

import { CircleCheck, CircleAlert, Info, X } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { cn } from "@/lib/utils";

type Tone = "success" | "error" | "info";
interface Toast {
  id: number;
  message: string;
  tone: Tone;
  action?: { label: string; onClick: () => void };
  persistent?: boolean;
}
interface ToastApi {
  show: (t: Omit<Toast, "id">) => number;
  dismiss: (id: number) => void;
}

const ToastContext = createContext<ToastApi | null>(null);
const ICONS = { success: CircleCheck, error: CircleAlert, info: Info };

/**
 * Lightweight toasts (no dependency): one polite live region above the phone navigation.
 * Toasts confirm an action or announce a state change; they never carry the only copy of
 * important information.
 */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(1);
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const show = useCallback(
    (t: Omit<Toast, "id">) => {
      const id = next.current++;
      setToasts((list) => [...list.filter((x) => x.message !== t.message), { ...t, id }].slice(-3));
      if (!t.persistent) window.setTimeout(() => dismiss(id), 5000);
      return id;
    },
    [dismiss],
  );
  const api = useMemo(() => ({ show, dismiss }), [show, dismiss]);
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-[1200] flex flex-col items-center gap-2 px-4 sm:bottom-6"
      >
        {toasts.map((t) => {
          const Icon = ICONS[t.tone];
          return (
            <div
              key={t.id}
              role={t.tone === "error" ? "alert" : "status"}
              className={cn(
                "animate-enter pointer-events-auto flex w-full max-w-md items-center gap-3 rounded-md bg-ink px-4 py-3 text-sm text-white shadow-[0_8px_24px_rgb(34_38_75/0.25)]",
              )}
            >
              <Icon
                className={cn(
                  "size-4 shrink-0",
                  t.tone === "success" && "text-[#7fd6a1]",
                  t.tone === "error" && "text-[#ff9aa3]",
                  t.tone === "info" && "text-ticket",
                )}
                aria-hidden="true"
              />
              <span className="flex-1">{t.message}</span>
              {t.action ? (
                <button
                  type="button"
                  onClick={() => {
                    t.action?.onClick();
                    dismiss(t.id);
                  }}
                  className="rounded-sm px-2 py-1 font-semibold text-ticket underline underline-offset-4"
                >
                  {t.action.label}
                </button>
              ) : null}
              <button
                type="button"
                aria-label="Dismiss"
                onClick={() => dismiss(t.id)}
                className="rounded-sm p-1 text-white/70 hover:text-white"
              >
                <X className="size-4" aria-hidden="true" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

const NOOP: ToastApi = { show: () => 0, dismiss: () => undefined };

export function useToast(): ToastApi {
  return useContext(ToastContext) ?? NOOP;
}
