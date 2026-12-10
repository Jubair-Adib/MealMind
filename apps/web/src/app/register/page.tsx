import type { Metadata } from "next";
import { BrandLockup } from "@/components/brand/logo";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { RegisterForm } from "./register-form";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <div className="flex flex-1 items-center justify-center bg-gradient-to-br from-hero-from via-background to-hero-to px-4 py-10">
      <div className="w-full max-w-md space-y-6">
        <div className="flex justify-center">
          <BrandLockup className="items-center text-center" />
        </div>
        <Card className="shadow-md">
          <CardHeader>
            <CardTitle className="text-2xl">Create your account</CardTitle>
            <CardDescription>
              Use your University of Dhaka email (an address ending in du.ac.bd). Once you confirm
              it from the link we send, your account is a verified DU email automatically. No ID
              card or document is needed. Other email addresses work too, without that badge.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <RegisterForm />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
