"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { DevDataBadge, PlaceStatusBadge, VisibilityBadge } from "@/components/catalog/badges";
import { EmptyState, ErrorState } from "@/components/catalog/states";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDate, SOURCE_LABELS } from "@/lib/catalog-format";
import { ApiError } from "@/services/api-client";
import { listAdminPlaces } from "@/services/admin-catalog";
import type { AdminPlaceListItem, Page, Visibility } from "@/types/api";

export function AdminPlaces() {
  const [q, setQ] = useState("");
  const [applied, setApplied] = useState({ q: "", visibility: "" as Visibility | "", offset: 0 });
  const [data, setData] = useState<{
    key: string;
    page?: Page<AdminPlaceListItem>;
    error?: string;
  } | null>(null);
  const key = JSON.stringify(applied);

  const load = useCallback(() => {
    listAdminPlaces(applied.q, applied.visibility, applied.offset)
      .then((page) => setData({ key, page }))
      .catch((e: unknown) =>
        setData({ key, error: e instanceof ApiError ? e.message : "Could not load places." }),
      );
  }, [applied, key]);
  useEffect(load, [load]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setApplied({ ...applied, q: q.trim(), offset: 0 });
  }

  const page = data?.key === key ? data.page : undefined;
  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <form onSubmit={search} className="flex flex-1 items-end gap-2" role="search">
          <div className="flex-1 space-y-1.5">
            <Label htmlFor="admin-q">Search name or reference</Label>
            <Input
              id="admin-q"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              className="h-10"
              maxLength={100}
            />
          </div>
          <Button type="submit" variant="outline" className="h-10">
            Search
          </Button>
        </form>
        <div className="space-y-1.5">
          <Label htmlFor="visibility">Show</Label>
          <select
            id="visibility"
            className="h-10 w-full rounded-lg border border-input bg-background px-2.5 text-base md:text-sm"
            value={applied.visibility}
            onChange={(e) =>
              setApplied({ ...applied, visibility: e.target.value as Visibility | "", offset: 0 })
            }
          >
            <option value="">All</option>
            <option value="draft">Drafts</option>
            <option value="published">Published</option>
            <option value="archived">Archived</option>
          </select>
        </div>
        <Link href="/admin/places/new" className={buttonVariants({ className: "h-10" })}>
          New place
        </Link>
      </div>
      {data?.key === key && data.error ? (
        <ErrorState message={data.error} onRetry={load} />
      ) : !page ? (
        <Skeleton className="h-40 w-full" />
      ) : page.items.length === 0 ? (
        <EmptyState title="No places found">Create a place or import a dataset.</EmptyState>
      ) : (
        <>
          <p className="text-sm text-muted-foreground" role="status">
            {page.total} places
          </p>
          <ul className="divide-y rounded-lg border">
            {page.items.map((p) => (
              <li key={p.id}>
                <Link
                  href={`/admin/places/${p.id}`}
                  className="block p-3 hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{p.name}</span>
                    <VisibilityBadge visibility={p.visibility} />
                    <PlaceStatusBadge status={p.status} />
                    {p.is_synthetic ? <DevDataBadge dataset={p.synthetic_dataset} /> : null}
                  </div>
                  <p className="text-sm text-muted-foreground">
                    {p.category.name}
                    {p.area ? ` · ${p.area.name}` : ""} · {p.menu_item_count} items ·{" "}
                    {SOURCE_LABELS[p.data_source]} · {p.verification_status} · updated{" "}
                    {formatDate(p.updated_at)}
                    {p.external_ref ? ` · ref ${p.external_ref}` : ""}
                  </p>
                </Link>
              </li>
            ))}
          </ul>
          <nav aria-label="Pagination" className="flex justify-between">
            <Button
              variant="outline"
              className="h-10"
              disabled={applied.offset === 0}
              onClick={() => setApplied({ ...applied, offset: Math.max(0, applied.offset - 20) })}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              className="h-10"
              disabled={applied.offset + 20 >= page.total}
              onClick={() => setApplied({ ...applied, offset: applied.offset + 20 })}
            >
              Next
            </Button>
          </nav>
        </>
      )}
    </div>
  );
}
