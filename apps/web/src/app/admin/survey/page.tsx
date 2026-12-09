import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { FieldSurveyList } from "./field-survey-list";

export const metadata: Metadata = { title: "Survey field list" };

export default function AdminSurveyPage() {
  return (
    <div className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:py-12">
      <h1 className="text-2xl font-semibold tracking-tight">Survey field list</h1>
      <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
        Places that surveyed students named as their go-to or nearest food place. Visit the most
        mentioned first and record them with the field guide; nothing here is published.
      </p>
      <div className="mt-6">
        <RequireAuth roles={["admin"]}>
          <FieldSurveyList />
        </RequireAuth>
      </div>
    </div>
  );
}
