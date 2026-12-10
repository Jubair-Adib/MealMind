"use client";

import { useEffect, useState } from "react";
import { EmailVerificationCard } from "@/app/account/account-view";
import { DuStatusBadge } from "@/components/auth/status-badges";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/hooks/use-auth";
import { formatDateTime } from "@/lib/format";
import { getDeployment } from "@/services/reviews";

/**
 * Student status by institutional email (ADR 0023): confirming an address at an accepted
 * domain verifies the account automatically. No document, form or administrator is involved.
 */
function StudentEmailCard() {
  const { me } = useAuth();
  const [domains, setDomains] = useState<string[] | null>(null);

  useEffect(() => {
    const ctrl = { cancelled: false };
    getDeployment()
      .then((d) => {
        if (!ctrl.cancelled) setDomains(d.institution.student_email_domains);
      })
      .catch(() => {
        if (!ctrl.cancelled) setDomains([]);
      });
    return () => {
      ctrl.cancelled = true;
    };
  }, []);

  if (!me) return null;
  const profile = me.profile;
  const status = profile?.du_verification_status ?? "unverified";
  const accepted = profile?.student_email_domain_accepted ?? false;
  const confirmed = me.user.email_verified_at !== null;
  const domainList = domains && domains.length ? domains.join(", ") : null;

  let explanation: string;
  if (me.user.is_synthetic) {
    explanation = "This is a synthetic development account, so it is never verified.";
  } else if (status === "verified") {
    explanation = `Your email ${me.user.email} is a confirmed University of Dhaka address.`;
  } else if (accepted && !confirmed) {
    explanation =
      "Your email is a University of Dhaka address. Confirm it with the link we sent (or send a new one below) and your account is verified automatically.";
  } else {
    explanation = `Your email ${me.user.email} is not a University of Dhaka address, so your account is not a verified DU email. You can still use MealMind and write reviews; they just do not carry the badge.`;
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>DU email verification</CardTitle>
        <CardDescription>
          Students are verified by confirming a University of Dhaka email address
          {domainList ? ` (${domainList}, including department addresses)` : ""}. No ID card,
          document or manual approval is needed. It shows the address belongs to DU, not that you
          are currently enrolled.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <DuStatusBadge status={status} />
          {status === "verified" && profile?.du_verified_at ? (
            <span className="text-sm text-muted-foreground">
              since {formatDateTime(profile.du_verified_at)}
            </span>
          ) : null}
        </div>
        <p className="text-sm" data-testid="student-email-explanation">
          {explanation}
        </p>
      </CardContent>
    </Card>
  );
}

export function VerificationView() {
  return (
    <div className="space-y-6">
      <StudentEmailCard />
      <EmailVerificationCard />
    </div>
  );
}
