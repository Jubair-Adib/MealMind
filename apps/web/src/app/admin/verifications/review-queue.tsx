"use client";

import { ExternalLink, FileText } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { EVIDENCE_LABELS } from "@/app/account/verification/verification-view";
import { SyntheticBadge } from "@/components/auth/status-badges";
import { FormError, TextareaField } from "@/components/forms/fields";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/hooks/use-auth";
import { formatDateTime } from "@/lib/format";
import { ApiError } from "@/services/api-client";
import { decideVerification, listReviewQueue, verificationProofUrl } from "@/services/verification";
import type { Page, ReviewQueueItem } from "@/types/api";

function RequestCard({
  item,
  canDecide,
  onDone,
}: {
  item: ReviewQueueItem;
  canDecide: boolean;
  onDone: () => void;
}) {
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function decide(approve: boolean) {
    if (note.trim().length < 3) {
      setError("Record what you checked (at least 3 characters) before deciding.");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await decideVerification(item.id, approve, note.trim());
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setPending(false);
    }
  }

  const noteId = `note-${item.id}`;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2 text-base">
          {item.applicant_display_name ?? "Unnamed student"}
          {item.applicant_is_synthetic ? <SyntheticBadge /> : null}
        </CardTitle>
        <CardDescription>
          {item.applicant_email} · {item.applicant_academic_unit ?? "No department"} · submitted{" "}
          {formatDateTime(item.submitted_at)}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p>
          <span className="font-medium">Evidence:</span> {EVIDENCE_LABELS[item.evidence_type]}
        </p>
        <p className="rounded-md bg-muted p-2 whitespace-pre-wrap">{item.evidence_description}</p>
        {item.has_proof ? (
          <div className="space-y-2 rounded-lg border bg-muted/20 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold">
                <FileText className="size-4 text-teal" aria-hidden="true" />
                Attached ID proof
                {item.proof_original_name ? (
                  <Badge variant="outline">{item.proof_original_name}</Badge>
                ) : null}
              </span>
              <a
                href={verificationProofUrl(item.id)}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-semibold text-teal underline underline-offset-4"
              >
                Open full proof
                <ExternalLink className="size-3.5" aria-hidden="true" />
              </a>
            </div>
            {item.proof_content_type?.startsWith("image/") ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={verificationProofUrl(item.id)}
                alt={`ID proof from ${item.applicant_display_name ?? item.applicant_email}`}
                className="max-h-64 w-auto rounded-md border bg-card object-contain"
              />
            ) : null}
          </div>
        ) : null}
        {canDecide ? (
          <>
            <TextareaField
              id={noteId}
              label="Decision note (required)"
              rows={2}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              hint="State what you physically checked. Approve only after checking real evidence."
            />
            <FormError message={error} />
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                className="h-10"
                disabled={pending}
                onClick={() => decide(true)}
              >
                Approve
              </Button>
              <Button
                type="button"
                variant="destructive"
                className="h-10"
                disabled={pending}
                onClick={() => decide(false)}
              >
                Reject
              </Button>
            </div>
          </>
        ) : (
          <p className="text-muted-foreground">
            Moderators can view the queue; only administrators decide.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

export function ReviewQueue() {
  const { me } = useAuth();
  const [page, setPage] = useState<Page<ReviewQueueItem> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    listReviewQueue("pending")
      .then(setPage)
      .catch((e: unknown) =>
        setError(e instanceof ApiError ? e.message : "Could not load the queue."),
      );
  }, []);
  useEffect(load, [load]);

  if (error) return <FormError message={error} />;
  if (!page)
    return (
      <p role="status" className="text-sm text-muted-foreground">
        Loading requests…
      </p>
    );
  if (page.items.length === 0)
    return <p className="text-sm text-muted-foreground">No pending requests.</p>;
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">{page.total} pending</p>
      {page.items.map((item) => (
        <RequestCard
          key={item.id}
          item={item}
          canDecide={me?.user.role === "admin"}
          onDone={load}
        />
      ))}
    </div>
  );
}
