import type { Metadata } from "next";
import { BrandLockup } from "@/components/brand/logo";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { RegisterForm } from "./register-form";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <div className="flex flex-1 items-center justify-center bg-gradient-to-br from-[#e7f4ef] via-background to-[#fff2e6] px-4 py-10 dark:from-[#0a2922] dark:via-background dark:to-[#1f160c]">
      <div className="w-full max-w-md space-y-6">
        <div className="flex justify-center">
          <BrandLockup className="items-center text-center" />
        </div>
        <Card className="shadow-md">
          <CardHeader>
            <CardTitle className="text-2xl">Create your account</CardTitle>
            <CardDescription>
              Student accounts start unverified. You can request DU-student verification with your
              ID proof after setting up your profile.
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
