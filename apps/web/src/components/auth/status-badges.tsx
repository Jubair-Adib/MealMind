import { Badge } from "@/components/ui/badge";
import type { DuVerificationStatus } from "@/types/api";

const DU_LABELS: Record<DuVerificationStatus, string> = {
  unverified: "Not verified as DU student",
  pending: "DU verification pending",
  verified: "Verified DU student",
  rejected: "DU verification not approved",
};

export function DuStatusBadge({ status }: { status: DuVerificationStatus }) {
  const variant =
    status === "verified" ? "default" : status === "rejected" ? "destructive" : "secondary";
  return <Badge variant={variant}>{DU_LABELS[status]}</Badge>;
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
