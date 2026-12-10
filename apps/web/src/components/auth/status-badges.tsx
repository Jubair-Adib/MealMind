import { Badge } from "@/components/ui/badge";
import type { DuVerificationStatus } from "@/types/api";

/** Verified = confirmed ownership of an accepted DU email address (not proof of enrolment). */
const DU_LABELS: Record<DuVerificationStatus, string> = {
  unverified: "DU email not verified",
  verified: "Verified DU email",
};

export function DuStatusBadge({ status }: { status: DuVerificationStatus }) {
  return (
    <Badge variant={status === "verified" ? "default" : "secondary"}>{DU_LABELS[status]}</Badge>
  );
}

export function EmailStatusBadge({ verifiedAt }: { verifiedAt: string | null }) {
  return (
    <Badge variant={verifiedAt ? "default" : "secondary"}>
      {verifiedAt ? "Email confirmed" : "Email not confirmed"}
    </Badge>
  );
}

export function SyntheticBadge() {
  return (
    <Badge variant="outline" title="Synthetic development data — not a real record">
      DEV data
    </Badge>
  );
}
