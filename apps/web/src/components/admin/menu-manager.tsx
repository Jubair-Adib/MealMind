"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { FormError, SelectField, SubmitButton, TextField } from "@/components/forms/fields";
import { NutritionForm } from "@/components/admin/nutrition-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { dhakaLocalToIso, nowDhakaLocal, optional, sourceOptions } from "@/lib/admin-options";
import { SOURCE_LABELS, formatBdt, formatDate } from "@/lib/catalog-format";
import { ApiError } from "@/services/api-client";
import {
  clearPrice,
  createMenuItem,
  listAdminMenu,
  priceHistory,
  recordPrice,
  setMenuItemArchived,
  updateMenuItem,
} from "@/services/admin-catalog";
import { listMealCategories } from "@/services/catalog";
import type { AdminMenuItem, Category, DataSource, PriceHistoryEntry } from "@/types/api";

const message = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong.");
const vegOptions = [
  { value: "yes", label: "Vegetarian" },
  { value: "no", label: "Not vegetarian" },
];

function PriceForm({ item, onDone }: { item: AdminMenuItem; onDone: () => void }) {
  const [price, setPrice] = useState("");
  const [observed, setObserved] = useState(nowDhakaLocal());
  const [source, setSource] = useState<DataSource | "">("field_survey");
  const [verified, setVerified] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = Number(price);
    if (!Number.isInteger(value) || value < 1 || value > 100000) {
      setError("Enter a whole number of taka between 1 and 100000.");
      return;
    }
    if (!source) {
      setError("Choose the source of this price.");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await recordPrice(item.id, {
        price_bdt: value,
        observed_at: dhakaLocalToIso(observed),
        data_source: source,
        verified,
        note: optional(note),
      });
      onDone();
    } catch (e) {
      setError(message(e));
    } finally {
      setPending(false);
    }
  }

  const id = `price-${item.id}`;
  return (
    <form
      onSubmit={submit}
      noValidate
      className="space-y-3 rounded-md bg-muted/40 p-3"
      aria-label={`Record price for ${item.name}`}
    >
      <FormError message={error} />
      <div className="grid gap-3 sm:grid-cols-3">
        <TextField
          id={`${id}-amount`}
          label="Price (Tk)"
          inputMode="numeric"
          value={price}
          onChange={(e) => setPrice(e.target.value.replace(/\D/g, ""))}
        />
        <TextField
          id={`${id}-observed`}
          label="Seen at (Dhaka time)"
          type="datetime-local"
          value={observed}
          onChange={(e) => setObserved(e.target.value)}
        />
        <SelectField
          id={`${id}-source`}
          label="Source"
          value={source}
          options={sourceOptions}
          onChange={(e) => setSource(e.target.value as DataSource)}
        />
      </div>
      <TextField
        id={`${id}-note`}
        label="Note (optional)"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        maxLength={300}
      />
      <label className="flex min-h-10 items-center gap-2 text-sm">
        <input
          type="checkbox"
          className="size-4 accent-primary"
          checked={verified}
          onChange={(e) => setVerified(e.target.checked)}
        />
        I checked this price first-hand (menu board, receipt or staff on site)
      </label>
      <p className="text-xs text-muted-foreground">
        New prices are added to the history. The newest observation becomes the current price.
      </p>
      <SubmitButton pending={pending} pendingLabel="Saving…">
        Save price
      </SubmitButton>
    </form>
  );
}

function History({ itemId }: { itemId: string }) {
  const [rows, setRows] = useState<PriceHistoryEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    priceHistory(itemId)
      .then(setRows)
      .catch((e: unknown) => setError(message(e)));
  }, [itemId]);
  if (error) return <FormError message={error} />;
  if (!rows) return <Skeleton className="h-12 w-full" />;
  if (rows.length === 0)
    return <p className="text-sm text-muted-foreground">No price observations yet.</p>;
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">Price history</caption>
      <thead>
        <tr className="text-left text-muted-foreground">
          <th className="py-1 font-medium">Price</th>
          <th className="py-1 font-medium">Seen</th>
          <th className="py-1 font-medium">Source</th>
          <th className="py-1 font-medium">Status</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.id} className="border-t">
            <td className="py-1 tabular-nums">
              {formatBdt(r.price_bdt)}{" "}
              {r.is_current ? <Badge variant="outline">current</Badge> : null}
            </td>
            <td className="py-1">{formatDate(r.observed_at)}</td>
            <td className="py-1">{SOURCE_LABELS[r.data_source]}</td>
            <td className="py-1">{r.verification_status}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ItemRow({
  item,
  categories,
  onChange,
}: {
  item: AdminMenuItem;
  categories: Category[];
  onChange: () => void;
}) {
  const [panel, setPanel] = useState<"none" | "price" | "history" | "edit" | "clear" | "nutrition">(
    "none",
  );
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [edit, setEdit] = useState({
    name: item.name,
    category: item.meal_category?.slug ?? "",
    available: item.is_available,
    veg: item.is_vegetarian === null ? "" : item.is_vegetarian ? "yes" : "no",
    dietSource: (item.dietary_info_source ?? "") as DataSource | "",
  });
  const toggle = (p: typeof panel) => setPanel((current) => (current === p ? "none" : p));

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      setPanel("none");
      onChange();
    } catch (e) {
      setError(message(e));
    }
  }

  return (
    <li className="space-y-2 p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-medium">
            {item.name} {item.archived_at ? <Badge variant="destructive">Archived</Badge> : null}{" "}
            {!item.is_available ? <Badge variant="secondary">Unavailable</Badge> : null}
          </p>
          <p className="text-sm text-muted-foreground">
            {item.meal_category?.name ?? "No category"} ·{" "}
            {item.price_bdt !== null
              ? `${formatBdt(item.price_bdt)} (${item.price_status})`
              : "Price unknown"}{" "}
            · {item.price_history_count} price{" "}
            {item.price_history_count === 1 ? "record" : "records"}
            {item.nutrition
              ? ` · ${item.nutrition.calories_kcal} kcal (${item.nutrition.basis})`
              : " · no nutrition"}
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {!item.archived_at ? (
            <>
              <Button
                size="sm"
                variant="outline"
                aria-expanded={panel === "price"}
                onClick={() => toggle("price")}
              >
                Record price
              </Button>
              <Button
                size="sm"
                variant="outline"
                aria-expanded={panel === "edit"}
                onClick={() => toggle("edit")}
              >
                Edit
              </Button>
              <Button
                size="sm"
                variant="outline"
                aria-expanded={panel === "nutrition"}
                onClick={() => toggle("nutrition")}
              >
                Nutrition
              </Button>
            </>
          ) : null}
          <Button
            size="sm"
            variant="ghost"
            aria-expanded={panel === "history"}
            onClick={() => toggle("history")}
          >
            History
          </Button>
          {item.price_bdt !== null && !item.archived_at ? (
            <Button
              size="sm"
              variant="ghost"
              aria-expanded={panel === "clear"}
              onClick={() => toggle("clear")}
            >
              Mark price unknown
            </Button>
          ) : null}
          <Button
            size="sm"
            variant="ghost"
            onClick={() => run(() => setMenuItemArchived(item.id, !item.archived_at))}
          >
            {item.archived_at ? "Restore" : "Archive"}
          </Button>
        </div>
      </div>
      <FormError message={error} />
      {panel === "price" ? (
        <PriceForm
          item={item}
          onDone={() => {
            setPanel("none");
            onChange();
          }}
        />
      ) : null}
      {panel === "history" ? <History itemId={item.id} /> : null}
      {panel === "nutrition" ? (
        <NutritionForm
          item={item}
          onDone={() => {
            setPanel("none");
            onChange();
          }}
        />
      ) : null}
      {panel === "clear" ? (
        <form
          className="flex flex-col gap-2 sm:flex-row sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            void run(() => clearPrice(item.id, reason));
          }}
        >
          <div className="flex-1">
            <TextField
              id={`reason-${item.id}`}
              label="Why is the price unknown now?"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              maxLength={300}
            />
          </div>
          <Button type="submit" className="h-10" disabled={reason.trim().length < 3}>
            Confirm
          </Button>
        </form>
      ) : null}
      {panel === "edit" ? (
        <form
          className="space-y-3 rounded-md bg-muted/40 p-3"
          onSubmit={(e) => {
            e.preventDefault();
            void run(() =>
              updateMenuItem(item.id, {
                name: edit.name.trim(),
                meal_category_slug: edit.category || null,
                is_available: edit.available,
                is_vegetarian: edit.veg === "" ? null : edit.veg === "yes",
                dietary_info_source:
                  edit.veg === "" && !item.dietary_notes ? null : edit.dietSource || null,
              }),
            );
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField
              id={`name-${item.id}`}
              label="Name"
              value={edit.name}
              onChange={(e) => setEdit({ ...edit, name: e.target.value })}
              maxLength={160}
            />
            <SelectField
              id={`cat-${item.id}`}
              label="Meal category"
              placeholder="None"
              value={edit.category}
              options={categories.map((c) => ({ value: c.slug, label: c.name }))}
              onChange={(e) => setEdit({ ...edit, category: e.target.value })}
            />
            <SelectField
              id={`veg-${item.id}`}
              label="Vegetarian?"
              placeholder="Unknown"
              value={edit.veg}
              options={vegOptions}
              onChange={(e) => setEdit({ ...edit, veg: e.target.value })}
            />
            <SelectField
              id={`dsrc-${item.id}`}
              label="Dietary info source"
              placeholder="—"
              value={edit.dietSource}
              options={sourceOptions}
              onChange={(e) => setEdit({ ...edit, dietSource: e.target.value as DataSource })}
              hint="Required when vegetarian is known."
            />
          </div>
          <label className="flex min-h-10 items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={edit.available}
              onChange={(e) => setEdit({ ...edit, available: e.target.checked })}
            />
            Currently available
          </label>
          <Button type="submit" className="h-10">
            Save item
          </Button>
        </form>
      ) : null}
    </li>
  );
}

function AddItemForm({
  placeId,
  categories,
  onAdded,
}: {
  placeId: string;
  categories: Category[];
  onAdded: () => void;
}) {
  const [form, setForm] = useState({
    name: "",
    category: "",
    source: "field_survey" as DataSource | "",
    price: "",
    observed: nowDhakaLocal(),
    verified: false,
  });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const price = form.price ? Number(form.price) : null;
    if (form.name.trim().length < 2) return setError("Enter the item name.");
    if (!form.source) return setError("Choose the information source.");
    if (price !== null && (!Number.isInteger(price) || price < 1 || price > 100000))
      return setError("Price must be a whole number of taka, or empty if unknown.");
    setPending(true);
    setError(null);
    try {
      await createMenuItem(placeId, {
        name: form.name.trim(),
        description: null,
        meal_category_slug: form.category || null,
        is_available: true,
        is_vegetarian: null,
        dietary_notes: null,
        dietary_info_source: null,
        data_source: form.source,
        ...(price !== null
          ? {
              price: {
                price_bdt: price,
                observed_at: dhakaLocalToIso(form.observed),
                verified: form.verified,
              },
            }
          : {}),
      });
      setForm({ ...form, name: "", price: "", verified: false });
      onAdded();
    } catch (e) {
      setError(message(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      className="space-y-3 rounded-lg border p-3"
      aria-label="Add menu item"
    >
      <h3 className="font-medium">Add menu item</h3>
      <FormError message={error} />
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField
          id="new-item-name"
          label="Item name"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          maxLength={160}
        />
        <SelectField
          id="new-item-category"
          label="Meal category"
          placeholder="None"
          value={form.category}
          options={categories.map((c) => ({ value: c.slug, label: c.name }))}
          onChange={(e) => setForm({ ...form, category: e.target.value })}
        />
        <SelectField
          id="new-item-source"
          label="Information source"
          value={form.source}
          options={sourceOptions}
          onChange={(e) => setForm({ ...form, source: e.target.value as DataSource })}
        />
        <TextField
          id="new-item-price"
          label="Price (Tk, empty = unknown)"
          inputMode="numeric"
          value={form.price}
          onChange={(e) => setForm({ ...form, price: e.target.value.replace(/\D/g, "") })}
        />
      </div>
      {form.price ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <TextField
            id="new-item-observed"
            label="Price seen at (Dhaka time)"
            type="datetime-local"
            value={form.observed}
            onChange={(e) => setForm({ ...form, observed: e.target.value })}
          />
          <label className="flex min-h-10 items-center gap-2 self-end text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={form.verified}
              onChange={(e) => setForm({ ...form, verified: e.target.checked })}
            />
            Checked first-hand
          </label>
        </div>
      ) : null}
      <SubmitButton pending={pending} pendingLabel="Adding…">
        Add item
      </SubmitButton>
    </form>
  );
}

export function MenuManager({ placeId, archived }: { placeId: string; archived: boolean }) {
  const [items, setItems] = useState<AdminMenuItem[] | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    listAdminMenu(placeId)
      .then(setItems)
      .catch((e: unknown) => setError(message(e)));
  }, [placeId]);
  useEffect(load, [load]);
  useEffect(() => {
    listMealCategories()
      .then(setCategories)
      .catch(() => undefined);
  }, []);

  return (
    <div className="space-y-4">
      <FormError message={error} />
      {items === null ? (
        <Skeleton className="h-24 w-full" />
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">No menu items yet.</p>
      ) : (
        <ul className="divide-y rounded-lg border" aria-label="Menu items">
          {items.map((item) => (
            <ItemRow
              key={`${item.id}-${item.updated_at}`}
              item={item}
              categories={categories}
              onChange={load}
            />
          ))}
        </ul>
      )}
      {archived ? (
        <p className="text-sm text-muted-foreground">Restore the place to add menu items.</p>
      ) : (
        <AddItemForm placeId={placeId} categories={categories} onAdded={load} />
      )}
    </div>
  );
}
