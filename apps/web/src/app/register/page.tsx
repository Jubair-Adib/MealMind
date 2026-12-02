import type { Metadata } from "next";
import { PageShell } from "@/components/layout/page-shell";
import { RegisterForm } from "./register-form";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <PageShell
      title="Create your account"
      description="Student accounts start unverified. You can request DU-student verification after setting up your profile."
    >
      <RegisterForm />
    </PageShell>
  );
}
