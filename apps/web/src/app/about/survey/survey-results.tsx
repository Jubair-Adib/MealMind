"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorState } from "@/components/catalog/states";
import { BarList, type BarItem } from "@/components/survey/bar-list";
import { Skeleton } from "@/components/ui/skeleton";
import { FACTOR_LABELS, getSurveySummary, pct } from "@/services/survey";
import type { CountShare, SurveySummary } from "@/types/survey";

const shareBars = (rows: CountShare[], n: number): BarItem[] =>
  rows.map((r) => ({
    label: r.groups ? `${r.value}, ${r.groups} combined` : r.value,
    value: r.count,
    display: `${pct(r.share)} (${r.count})`,
    detail: `${r.count} of ${n} respondents`,
  }));

const LIVING: Record<string, string> = {
  resident: "Live in a hall",
  non_resident: "Live outside the university",
  day_scholar: "Commute from home",
};

function Section({
  id,
  title,
  lead,
  children,
}: {
  id: string;
  title: string;
  lead?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-24 space-y-4 border-t pt-8">
      <div className="space-y-1">
        <h2 id={`${id}-h`} className="text-xl font-bold">
          {title}
        </h2>
        {lead ? <p className="max-w-2xl text-sm text-muted-foreground">{lead}</p> : null}
      </div>
      {children}
    </section>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-3 rounded-lg border bg-card p-4">
      <h3 className="font-sans text-sm font-semibold">{title}</h3>
      {children}
    </div>
  );
}

export function SurveyResults() {
  const [data, setData] = useState<SurveySummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let live = true;
    getSurveySummary()
      .then((d) => {
        if (live) setData(d);
      })
      .catch(() => {
        if (live) setError("The survey results could not be loaded.");
      });
    return () => {
      live = false;
    };
  }, [attempt]);
  const load = () => {
    setError(null);
    setAttempt((a) => a + 1);
  };

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!data) {
    return (
      <div aria-busy="true" aria-label="Loading survey results" className="space-y-4">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  const n = data.n;
  const waves = Object.values(data.waves);
  const d = data.defaults;
  return (
    <div className="space-y-10">
      <div className="grid gap-3 sm:grid-cols-3">
        {[
          {
            k: `${n}`,
            v: `students answered, from ${data.respondents.department_count} departments`,
          },
          {
            k: pct(data.spend.at_or_below_80_share),
            v: "usually spend Tk 80 or less on a meal or snack",
          },
          {
            k: pct(
              data.product.would_use
                .filter((w) => w.value.endsWith("yes"))
                .reduce((a, w) => a + w.share, 0),
            ),
            v: "would definitely or probably use MealMind",
          },
        ].map((s) => (
          <div key={s.v} className="rounded-lg border bg-card p-4">
            <p className="font-display text-3xl font-bold tabular-nums">{s.k}</p>
            <p className="mt-1 text-sm text-muted-foreground">{s.v}</p>
          </div>
        ))}
      </div>

      <div className="rounded-lg border-l-4 border-teal bg-muted/60 p-4 text-sm">
        <p className="font-semibold">Read these numbers as a class survey, not a census</p>
        <p className="mt-1">
          {data.provenance.representativeness} Answers were collected in two rounds:{" "}
          {waves
            .map(
              (w) =>
                `${w.n} between ${w.first_date} and ${w.last_date} (${pct(w.cse_share)} from CSE)`,
            )
            .join("; ")}
          . Ranges in brackets are 95% bootstrap intervals.
        </p>
      </div>

      <Section
        id="who"
        title="Who answered"
        lead="Department and hall groups with fewer than 3 students are combined, so no one can be picked out."
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Where they live">
            <BarList
              label="Living status"
              max={n}
              items={shareBars(
                data.respondents.living_status.map((r) => ({
                  ...r,
                  value: LIVING[r.value] ?? r.value,
                })),
                n,
              )}
            />
          </Panel>
          <Panel title="Departments">
            <BarList
              label="Departments"
              max={n}
              items={data.respondents.departments.map((r) => ({
                label: r.groups ? `${r.value} (${r.groups})` : r.value,
                value: r.count,
                display: `${r.count}`,
              }))}
            />
          </Panel>
        </div>
      </Section>

      <Section
        id="importance"
        title="What matters when choosing a place"
        lead="Each factor was rated from 1 (not important) to 5 (extremely important). Hygiene, food quality and distance lead; reviews matter least."
      >
        <Panel title="Average importance (1–5)">
          <BarList
            label="Average importance of each factor"
            max={5}
            items={data.importance.map((i) => ({
              label: i.label,
              value: i.mean,
              display: i.mean.toFixed(2),
              detail: `95% interval ${i.ci95[0].toFixed(2)}–${i.ci95[1].toFixed(2)}; ${pct(i.top2_share)} said very or extremely important`,
            }))}
          />
        </Panel>
      </Section>

      <Section
        id="money"
        title="Money"
        lead={`Most students spend Tk 50–80 on a meal; ${pct(data.spend.at_or_below_120_share)} spend Tk 120 or less.`}
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Usual cost of one meal or snack">
            <BarList label="Usual meal spend" max={n} items={shareBars(data.spend.bands, n)} />
          </Panel>
          <Panel title="Would pay more for better, cleaner food">
            <BarList
              label="Willingness to pay more"
              max={n}
              items={shareBars(data.spend.pay_more, n)}
            />
          </Panel>
        </div>
      </Section>

      <Section
        id="walking"
        title="Walking"
        lead={`${pct(data.walking.would_walk_extra_share)} would walk further for better food. Half are comfortable with ${data.walking.comfortable_walk_minutes.median} minutes or less in total.`}
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Walk to today's go-to place">
            <BarList
              label="Walk to go-to place"
              max={n}
              items={shareBars(data.walking.goto_distance, n)}
            />
          </Panel>
          <Panel title="Would walk further for better food">
            <BarList
              label="Extra walking for better food"
              max={n}
              items={shareBars(data.walking.travel_farther, n)}
            />
          </Panel>
        </div>
      </Section>

      <Section
        id="priorities"
        title="Trade-offs"
        lead="These answers set the order of the modes on the For You page."
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="When the budget is limited, what matters most">
            <BarList
              label="Priority on a limited budget"
              max={n}
              items={shareBars(data.tradeoffs.limited_budget_priority, n)}
            />
          </Panel>
          <Panel title="Two places cost the same: what decides">
            <BarList
              label="Tie-breaker at similar prices"
              max={n}
              items={shareBars(data.tradeoffs.similar_price_tiebreak, n)}
            />
          </Panel>
          <Panel title="Near and cheap, or further and better">
            <BarList
              label="Near versus better"
              max={n}
              items={shareBars(data.tradeoffs.near_vs_better, n)}
            />
          </Panel>
          <Panel title="Preferred option">
            <BarList
              label="Preferred option"
              max={n}
              items={shareBars(data.tradeoffs.preferred_option, n)}
            />
          </Panel>
        </div>
      </Section>

      <Section
        id="today"
        title="How students rate their usual place today"
        lead="Each student rated the place they eat at most (1–5). These are not linked to any MealMind listing and never become a place's rating."
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Average rating of their go-to place (1–5)">
            <BarList
              label="Ratings of current go-to place"
              max={5}
              items={data.current_habits.goto_place_ratings.map((r) => ({
                label: r.label,
                value: r.mean,
                display: r.mean.toFixed(2),
                detail: `95% interval ${r.ci95[0].toFixed(2)}–${r.ci95[1].toFixed(2)}`,
              }))}
            />
          </Panel>
          <Panel title="Why they choose it">
            <BarList
              label="Reasons for choosing the go-to place"
              max={n}
              items={shareBars(data.current_habits.choice_reasons.slice(0, 8), n)}
            />
          </Panel>
        </div>
      </Section>

      <Section
        id="wants"
        title="What students want from MealMind"
        lead={`Verified reviews from DU students were rated ${data.product.verified_reviews_useful.mean.toFixed(1)} of 5 for usefulness.`}
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Help me find…">
            <BarList label="What students want" max={n} items={shareBars(data.product.wants, n)} />
          </Panel>
          <Panel title="Most useful recommendation styles">
            <BarList
              label="Recommendation styles"
              max={n}
              items={shareBars(data.product.styles, n)}
            />
          </Panel>
          <Panel title="Would they rate places afterwards">
            <BarList
              label="Willingness to contribute ratings"
              max={n}
              items={shareBars(data.product.would_contribute, n)}
            />
          </Panel>
          <Panel title="Would they use MealMind">
            <BarList
              label="Intention to use"
              max={n}
              items={shareBars(data.product.would_use, n)}
            />
          </Panel>
        </div>
      </Section>

      <Section id="use" title="How MealMind uses these answers">
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[34rem] text-left text-sm">
            <caption className="sr-only">
              Survey findings and the product behaviour they set
            </caption>
            <thead className="bg-muted/60">
              <tr>
                <th scope="col" className="px-3 py-2 font-semibold">
                  Survey answer
                </th>
                <th scope="col" className="px-3 py-2 font-semibold">
                  What MealMind does with it
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              <tr>
                <td className="px-3 py-2 align-top">Importance of the six factors</td>
                <td className="px-3 py-2">
                  Default recommendation weights:{" "}
                  {Object.entries(d.weights)
                    .map(([f, w]) => `${FACTOR_LABELS[f] ?? f} ${Math.round(w * 100)}%`)
                    .join(", ")}
                  . You can change them in{" "}
                  <Link href="/account/preferences" className="underline underline-offset-2">
                    your preferences
                  </Link>
                  .
                </td>
              </tr>
              <tr>
                <td className="px-3 py-2 align-top">Usual meal spend</td>
                <td className="px-3 py-2">
                  Default budget Tk {d.budget_bdt}; budget shortcuts Tk 50, 80 and 120.
                </td>
              </tr>
              <tr>
                <td className="px-3 py-2 align-top">Paying more for better food</td>
                <td className="px-3 py-2">
                  Default budget flexibility {d.flexibility_pct}%: a little over budget is allowed,
                  ranked lower.
                </td>
              </tr>
              <tr>
                <td className="px-3 py-2 align-top">Walking distance and extra minutes</td>
                <td className="px-3 py-2">
                  Default comfortable walk {d.max_walk_minutes} minutes.
                </td>
              </tr>
              <tr>
                <td className="px-3 py-2 align-top">Priority on a limited budget</td>
                <td className="px-3 py-2">Order of the recommendation modes.</td>
              </tr>
              <tr>
                <td className="px-3 py-2 align-top">Willingness to rate</td>
                <td className="px-3 py-2">
                  Reviews stay short: two required stars, the rest optional.
                </td>
              </tr>
              <tr>
                <td className="px-3 py-2 align-top">Places students named</td>
                <td className="px-3 py-2">
                  The team&apos;s list of places to visit and record first. Survey answers never
                  become ratings of real places.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted-foreground">{d.method}</p>
      </Section>
    </div>
  );
}
