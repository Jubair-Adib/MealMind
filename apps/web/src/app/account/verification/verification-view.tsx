"use client";

import { FileText, Upload, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { EmailVerificationCard } from "@/app/account/account-view";
import { DuStatusBadge } from "@/components/auth/status-badges";
import { FormError, SelectField, SubmitButton, TextareaField } from "@/components/forms/fields";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/hooks/use-auth";
import { formatDateTime } from "@/lib/format";
import { ApiError } from "@/services/api-client";
import {
  getMyVerification,
  submitVerification,
  verificationProofUrl,
  withdrawVerification,
} from "@/services/verification";
import type { EvidenceType, MyVerificationStatus } from "@/types/api";

const MAX_PROOF_BYTES = 1_500_000;
const ALLOWED_PROOF_TYPES = new Set(["image/png", "image/jpeg", "image/webp", "application/pdf"]);

function readAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : "";
      const idx = result.indexOf(",");
      resolve(idx >= 0 ? result.slice(idx + 1) : result);
    };
    reader.onerror = () => reject(new Error("Could not read file."));
    reader.readAsDataURL(file);
  });
}

export const EVIDENCE_LABELS: Record<EvidenceType, string> = {
  student_id_card: "DU student ID card",
  registration_card: "DU registration card",
  admission_letter: "Admission letter",
  in_person: "In-person check by an administrator",
  other_document: "Other official document",
};

function DuVerificationCard() {
  const { me, refresh } = useAuth();
  const [data, setData] = useState<MyVerificationStatus | null>(null);
  const [evidenceType, setEvidenceType] = useState<EvidenceType | "">("");
  const [description, setDescription] = useState("");
  const [proofFile, setProofFile] = useState<{
    file: File;
    previewUrl: string | null;
  } | null>(null);
  const [errors, setErrors] = useState<Record<string, string | undefined>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    return () => {
      if (proofFile?.previewUrl) URL.revokeObjectURL(proofFile.previewUrl);
    };
  }, [proofFile]);

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!ALLOWED_PROOF_TYPES.has(file.type)) {
      setErrors((prev) => ({
        ...prev,
        proofFile: "Upload a PNG, JPG, WebP image or a PDF document.",
      }));
      return;
    }
    if (file.size > MAX_PROOF_BYTES) {
      setErrors((prev) => ({
        ...prev,
        proofFile: "ID proof must be 1.5 MB or smaller.",
      }));
      return;
    }
    setErrors((prev) => ({ ...prev, proofFile: undefined }));
    const previewUrl = file.type.startsWith("image/") ? URL.createObjectURL(file) : null;
    setProofFile({ file, previewUrl });
  }

  const load = useCallback(() => {
    getMyVerification()
      .then(setData)
      .catch((e: unknown) =>
        setFormError(e instanceof ApiError ? e.message : "Could not load status."),
      );
  }, []);
  useEffect(load, [load]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = {
      evidenceType: evidenceType ? undefined : "Choose the evidence you will present.",
      description:
        description.trim().length >= 10 ? undefined : "Describe it in at least 10 characters.",
    };
    setErrors(next);
    setFormError(null);
    if (next.evidenceType || next.description) return;
    setPending(true);
    try {
      const proof = proofFile
        ? { dataBase64: await readAsBase64(proofFile.file), filename: proofFile.file.name }
        : null;
      setData(await submitVerification(evidenceType as EvidenceType, description.trim(), proof));
      setDescription("");
      setProofFile(null);
      await refresh();
    } catch (e) {
      setFormError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    } finally {
      setPending(false);
    }
  }

  async function withdraw(id: string) {
    try {
      setData(await withdrawVerification(id));
      await refresh();
    } catch (e) {
      setFormError(e instanceof ApiError ? e.message : "Could not withdraw the request.");
    }
  }

  const profileComplete = me?.profile?.is_complete ?? false;
  const status =
    data?.du_verification_status ?? me?.profile?.du_verification_status ?? "unverified";
  const canSubmit = status === "unverified" || status === "rejected";
  const pendingRequest = data?.requests.find((r) => r.status === "pending");

  return (
    <Card>
      <CardHeader>
        <CardTitle>DU-student verification</CardTitle>
        <CardDescription>
          A verified badge appears only after an administrator has checked your evidence. Signing
          up, confirming your email, or the email domain you use never makes you verified.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <DuStatusBadge status={status} />
          {data?.du_verified_at ? (
            <span className="text-sm text-muted-foreground">
              since {formatDateTime(data.du_verified_at)}
            </span>
          ) : null}
        </div>
        <FormError message={formError} />

        {me?.user.is_synthetic ? (
          <p className="text-sm text-muted-foreground">
            This is a synthetic development account; it cannot be DU-verified.
          </p>
        ) : canSubmit && !profileComplete ? (
          <p className="text-sm">
            <Link
              href="/profile/setup"
              className="font-medium text-primary underline-offset-4 hover:underline"
            >
              Complete your student profile
            </Link>{" "}
            before requesting verification.
          </p>
        ) : canSubmit ? (
          <form
            noValidate
            onSubmit={onSubmit}
            className="space-y-4"
            aria-label="Request DU-student verification"
          >
            <SelectField
              id="evidenceType"
              label="Evidence you will present"
              placeholder="Select…"
              options={Object.entries(EVIDENCE_LABELS).map(([value, label]) => ({ value, label }))}
              value={evidenceType}
              onChange={(e) => setEvidenceType(e.target.value as EvidenceType | "")}
              error={errors.evidenceType}
            />
            <TextareaField
              id="description"
              label="How and when can an administrator check it?"
              rows={4}
              maxLength={1000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              error={errors.description}
              hint="For example: “Attached my DU ID card photo, or I can show it at the MealMind desk in TSC.”"
            />
            <div className="space-y-2">
              <label htmlFor="id-proof-file" className="block text-sm font-medium">
                ID proof document (PNG, JPG, WebP, or PDF, up to 1.5 MB)
              </label>
              <label
                htmlFor="id-proof-file"
                className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-input bg-muted/30 px-4 py-5 text-center transition-colors hover:border-ring hover:bg-muted/50"
              >
                <Upload className="size-5 text-teal" aria-hidden="true" />
                <span className="text-sm font-medium">
                  {proofFile ? "Replace selected ID proof" : "Click to upload your DU ID proof"}
                </span>
                <span className="text-xs text-muted-foreground">
                  Stored privately and visible only to you and verification administrators.
                </span>
                <input
                  id="id-proof-file"
                  type="file"
                  accept="image/png,image/jpeg,image/webp,application/pdf"
                  className="sr-only"
                  onChange={onFileChange}
                />
              </label>
              {errors.proofFile ? (
                <p role="alert" className="text-xs text-destructive">
                  {errors.proofFile}
                </p>
              ) : null}
              {proofFile ? (
                <div className="flex items-center gap-3 rounded-lg border bg-card p-3">
                  {proofFile.previewUrl ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={proofFile.previewUrl}
                      alt="Selected ID proof preview"
                      className="size-16 rounded border object-cover"
                    />
                  ) : (
                    <div className="flex size-16 items-center justify-center rounded border bg-muted">
                      <FileText className="size-6 text-muted-foreground" aria-hidden="true" />
                    </div>
                  )}
                  <div className="min-w-0 flex-1 text-sm">
                    <p className="truncate font-medium">{proofFile.file.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {(proofFile.file.size / 1024).toFixed(0)} KB
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    aria-label="Remove ID proof"
                    onClick={() => setProofFile(null)}
                  >
                    <X className="size-4" />
                  </Button>
                </div>
              ) : null}
            </div>
            <SubmitButton pending={pending} pendingLabel="Submitting…">
              Request verification
            </SubmitButton>
          </form>
        ) : null}

        {pendingRequest ? (
          <div className="space-y-2 rounded-lg border p-3 text-sm">
            <p>
              Request submitted {formatDateTime(pendingRequest.submitted_at)}. An administrator will
              review it.
            </p>
            <Button
              type="button"
              variant="outline"
              className="h-10"
              onClick={() => withdraw(pendingRequest.id)}
            >
              Withdraw request
            </Button>
          </div>
        ) : null}

        {data && data.requests.length > 0 ? (
          <section aria-labelledby="history">
            <h3 id="history" className="mb-2 text-sm font-semibold">
              Request history
            </h3>
            <ul className="divide-y rounded-lg border text-sm">
              {data.requests.map((r) => (
                <li key={r.id} className="space-y-1 p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="outline">{r.status}</Badge>
                    <span>{EVIDENCE_LABELS[r.evidence_type]}</span>
                  </div>
                  <p className="text-muted-foreground">
                    Submitted {formatDateTime(r.submitted_at)}
                  </p>
                  {r.has_proof ? (
                    <p className="flex flex-wrap items-center gap-2 text-xs">
                      <Badge variant="secondary">ID proof attached</Badge>
                      <a
                        href={verificationProofUrl(r.id)}
                        target="_blank"
                        rel="noreferrer"
                        className="font-medium text-teal underline underline-offset-4"
                      >
                        {r.proof_original_name ?? "View uploaded ID proof"}
                      </a>
                    </p>
                  ) : null}
                  {r.decision_note ? <p>Administrator note: {r.decision_note}</p> : null}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        <Link href="/account" className={buttonVariants({ variant: "ghost", className: "h-10" })}>
          Back to account
        </Link>
      </CardContent>
    </Card>
  );
}

export function VerificationView() {
  return (
    <>
      <EmailVerificationCard />
      <DuVerificationCard />
    </>
  );
}
