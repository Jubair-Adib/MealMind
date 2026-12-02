import type { Metadata, Viewport } from "next";
import { Suspense } from "react";
import { AuthProvider } from "@/components/auth/auth-provider";
import { LocationProvider } from "@/components/location/location-provider";
import { DemoBanner } from "@/components/layout/demo-banner";
import { MobileNav } from "@/components/layout/mobile-nav";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { ServiceWorkerRegistrar } from "@/components/pwa/service-worker-registrar";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "MealMind", template: "%s · MealMind" },
  description: "Student-focused food discovery and recommendations around the University of Dhaka.",
  applicationName: "MealMind",
  appleWebApp: { capable: true, title: "MealMind", statusBarStyle: "default" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#faf7ef" },
    { media: "(prefers-color-scheme: dark)", color: "#1a211d" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <AuthProvider>
          <DemoBanner />
          <SiteHeader />
          <LocationProvider>
            <main className="flex flex-1 flex-col">{children}</main>
          </LocationProvider>
          <SiteFooter />
          <Suspense fallback={null}>
            <MobileNav />
          </Suspense>
        </AuthProvider>
        <ServiceWorkerRegistrar />
      </body>
    </html>
  );
}
