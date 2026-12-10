import type { Metadata } from "next";
import { Suspense } from "react";
import { BrandLockup } from "@/components/brand/logo";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <div className="flex flex-1 items-center justify-center bg-gradient-to-br from-[#e7f4ef] via-background to-[#fff2e6] px-4 py-10 dark:from-[#0a2922] dark:via-background dark:to-[#1f160c]">
      <div className="w-full max-w-md space-y-6">
        <div className="flex justify-center">
          <BrandLockup className="items-center text-center" />
        </div>
        <Card className="shadow-md">
          <CardHeader>
            <CardTitle className="text-2xl">Sign in</CardTitle>
            <CardDescription>Use the email and password for your MealMind account.</CardDescription>
          </CardHeader>
          <CardContent>
            <Suspense fallback={<p className="text-sm text-muted-foreground">Loading…</p>}>
              <LoginForm />
            </Suspense>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
