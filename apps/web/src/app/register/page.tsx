import type { Metadata } from "next";
import { AuthFrame } from "@/components/auth/auth-frame";
import { RegisterForm } from "./register-form";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <AuthFrame
      title="Create your account"
      description={
        <>
          Use your University of Dhaka email (ending in du.ac.bd). Confirm it from the link we send
          and your account becomes a verified DU email automatically. Other addresses work too,
          without that badge.
        </>
      }
    >
      <RegisterForm />
    </AuthFrame>
  );
}
