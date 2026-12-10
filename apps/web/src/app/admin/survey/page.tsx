import type { Metadata } from "next";
import { RequireAuth } from "@/components/auth/require-auth";
import { FieldSurveyList } from "./field-survey-list";
import { PageHeader } from "@/components/layout/page-shell";

export const metadata: Metadata = { title: "Survey field list" };

export default function AdminSurveyPage() {
  return (
    <div className="w-full max-w-6xl min-w-0 px-4 pt-8 pb-16 sm:px-8">
      <PageHeader
        title={"Survey field list"}
        description={
          <>
            Places that surveyed students named as their go-to or nearest food place. Visit the most
            mentioned first and record them with the field guide; nothing here is published.
          </>
        }
      />
      <div className="mt-8">
        <RequireAuth roles={["admin"]}>
          <FieldSurveyList />
        </RequireAuth>
      </div>
    </div>
  );
}
