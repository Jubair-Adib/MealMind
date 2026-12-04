import type { Metadata, Viewport } from "next";
import { Suspense } from "react";
import { AuthProvider } from "@/components/auth/auth-provider";
import { LocationProvider } from "@/components/location/location-provider";
import { DemoBanner } from "@/components/layout/demo-banner";
import { MobileNav } from "@/components/layout/mobile-nav";
import { SiteFooter } from "@/components/layout/site-footer";
import { HeaderFallback, SiteHeader } from "@/components/layout/site-header";
import { ServiceWorkerRegistrar } from "@/components/pwa/service-worker-registrar";
import { ToastProvider } from "@/components/ui/toast";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "MealMind", template: "%s · MealMind" },
  description: "Student-focused food discovery and recommendations around the University of Dhaka.",
  applicationName: "MealMind",
  appleWebApp: { capable: true, title: "MealMind", statusBarStyle: "default" },
  formatDetection: { telephone: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#15172b" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <a
          href="#main"
          className="sr-only z-[1300] rounded-md bg-ink px-4 py-2 text-white focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
        >
          Skip to content
        </a>
        <ToastProvider>
          <AuthProvider>
            <DemoBanner />
            <Suspense fallback={<HeaderFallback />}>
              <SiteHeader />
            </Suspense>
            <LocationProvider>
              <main id="main" tabIndex={-1} className="flex flex-1 flex-col outline-none">
                {children}
              </main>
            </LocationProvider>
            <Suspense fallback={null}>
              <SiteFooter />
            </Suspense>
            <Suspense fallback={null}>
              <MobileNav />
            </Suspense>
          </AuthProvider>
          <ServiceWorkerRegistrar />
        </ToastProvider>
      </body>
    </html>
  );
}
