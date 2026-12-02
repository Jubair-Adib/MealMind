"use client";

import { useCallback, useEffect, useState } from "react";
import { DevDataBadge } from "@/components/catalog/badges";
import { FormError, SelectField } from "@/components/forms/fields";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { formatDate } from "@/lib/catalog-format";
import { ApiError } from "@/services/api-client";
import {
  commitImport,
  listImportBatches,
  previewImport,
  rawBatchUrl,
  templateUrl,
} from "@/services/imports";
import type { ImportBatch, ImportKind, ImportReport } from "@/types/api";

const MAX_BYTES = 1_000_000;
const KINDS: { value: ImportKind; label: string }[] = [
  { value: "campus_areas", label: "1. Campus areas" },
  { value: "food_places", label: "2. Food places" },
  { value: "menu_items", label: "3. Menu items & prices" },
  { value: "field_observations", label: "4. Field observations" },
];

function Report({ report }: { report: ImportReport }) {
  const errors = report.issues.filter((i) => i.severity === "error");
  return (
    <section aria-labelledby="report-heading" className="space-y-3 rounded-lg border p-3">
      <h2 id="report-heading" className="font-semibold">
        {report.committed ? "Imported" : report.already_imported ? "Already imported" : "Preview"}:{" "}
        {report.filename}
      </h2>
      <div role="status" className="flex flex-wrap items-center gap-2 text-sm">
        <span>{report.row_count} rows</span>
        <Badge variant="default">{report.counts.create} new</Badge>
        <Badge variant="secondary">{report.counts.update} updated</Badge>
        <Badge variant="outline">{report.counts.unchanged} unchanged</Badge>
        {report.counts.error > 0 || errors.length > 0 ? (
          <Badge variant="destructive">{errors.length} errors</Badge>
        ) : null}
        {report.is_synthetic ? <DevDataBadge /> : null}
      </div>
      {report.already_imported ? (
        <p className="text-sm">This exact file was imported before; nothing will change.</p>
      ) : null}
      {report.issues.length > 0 ? (
        <div className="max-h-80 overflow-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Problems found</caption>
            <thead>
              <tr className="text-left text-muted-foreground">
                <th className="py-1 pr-2 font-medium">Row</th>
                <th className="py-1 pr-2 font-medium">Column</th>
                <th className="py-1 font-medium">Problem</th>
              </tr>
            </thead>
            <tbody>
              {report.issues.map((issue, i) => (
                <tr key={i} className="border-t align-top">
                  <td className="py-1 pr-2 tabular-nums">{issue.row ?? "file"}</td>
                  <td className="py-1 pr-2">{issue.column ?? "—"}</td>
                  <td className={issue.severity === "error" ? "py-1 text-destructive" : "py-1"}>
                    {issue.message}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {report.issues_truncated ? (
            <p className="text-xs text-muted-foreground">Only the first 500 problems are shown.</p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

export function ImportManager() {
  const [kind, setKind] = useState<ImportKind>("food_places");
  const [file, setFile] = useState<{ name: string; content: string } | null>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<"preview" | "commit" | null>(null);
  const [batches, setBatches] = useState<ImportBatch[]>([]);

  const loadBatches = useCallback(() => {
    listImportBatches()
      .then((p) => setBatches(p.items))
      .catch(() => undefined);
  }, []);
  useEffect(loadBatches, [loadBatches]);

  async function choose(input: HTMLInputElement) {
    setReport(null);
    setError(null);
    const chosen = input.files?.[0];
    if (!chosen) return setFile(null);
    if (chosen.size > MAX_BYTES) {
      setFile(null);
      return setError(
        `The file is larger than ${MAX_BYTES / 1_000_000} MB. Split it into smaller files.`,
      );
    }
    if (!chosen.name.toLowerCase().endsWith(".csv")) {
      setFile(null);
      return setError("Choose a .csv file (export as 'CSV UTF-8').");
    }
    setFile({ name: chosen.name.replace(/[^\w .()-]/g, "_"), content: await chosen.text() });
  }

  async function run(mode: "preview" | "commit") {
    if (!file) return;
    setPending(mode);
    setError(null);
    try {
      const result =
        mode === "preview"
          ? await previewImport(kind, file.name, file.content)
          : await commitImport(kind, file.name, file.content);
      setReport(result);
      if (mode === "commit") loadBatches();
    } catch (e) {
      if (e instanceof ApiError && e.code === "import_invalid") {
        setError(e.message);
      } else setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setPending(null);
    }
  }

  const canCommit = Boolean(
    file && report && report.valid && !report.committed && !report.already_imported,
  );
  return (
    <div className="space-y-6">
      <div className="space-y-4 rounded-lg border p-4">
        <SelectField
          id="kind"
          label="Dataset type (import in this order)"
          value={kind}
          options={KINDS}
          onChange={(e) => {
            setKind(e.target.value as ImportKind);
            setReport(null);
          }}
        />
        <div className="space-y-1.5">
          <Label htmlFor="file">CSV file (UTF-8, max 1 MB / 5,000 rows)</Label>
          <input
            id="file"
            type="file"
            accept=".csv,text/csv"
            className="block w-full text-sm file:mr-3 file:h-10 file:rounded-lg file:border file:border-input file:bg-background file:px-3"
            onChange={(e) => void choose(e.currentTarget)}
          />
        </div>
        <FormError message={error} />
        <div className="flex flex-wrap gap-2">
          <Button
            className="h-10"
            variant="outline"
            disabled={!file || pending !== null}
            onClick={() => void run("preview")}
          >
            {pending === "preview" ? "Checking…" : "Preview"}
          </Button>
          <Button
            className="h-10"
            disabled={!canCommit || pending !== null}
            onClick={() => void run("commit")}
          >
            {pending === "commit" ? "Importing…" : "Import"}
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          Preview never changes data. Import is all-or-nothing: if any row has an error, nothing is
          saved.
        </p>
      </div>

      {report ? <Report report={report} /> : null}

      <section aria-labelledby="templates-heading" className="space-y-2">
        <h2 id="templates-heading" className="font-semibold">
          Templates
        </h2>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {KINDS.map((k) => (
            <li key={k.value}>
              <a className="underline underline-offset-4" href={templateUrl(k.value)} download>
                {k.value}.csv
              </a>
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted-foreground">
          Field guide and data dictionary: docs/DATA_COLLECTION.md
        </p>
      </section>

      <section aria-labelledby="batches-heading" className="space-y-2">
        <h2 id="batches-heading" className="font-semibold">
          Recent imports
        </h2>
        {batches.length === 0 ? (
          <p className="text-sm text-muted-foreground">No imports yet.</p>
        ) : (
          <ul className="divide-y rounded-lg border text-sm">
            {batches.map((b) => (
              <li key={b.id} className="flex flex-wrap items-center justify-between gap-2 p-3">
                <div>
                  <p className="font-medium">
                    {b.filename} {b.is_synthetic ? <DevDataBadge /> : null}
                  </p>
                  <p className="text-muted-foreground">
                    {b.kind} · {b.created_count} new, {b.updated_count} updated, {b.unchanged_count}{" "}
                    unchanged · {formatDate(b.committed_at)} · {b.imported_by_email ?? "unknown"}
                  </p>
                </div>
                <a className="underline underline-offset-4" href={rawBatchUrl(b.id)} download>
                  Original file
                </a>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
