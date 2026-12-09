# Survey responses in Git history: remediation plan

Status: **plan only — nothing has been rewritten or force-pushed.** Every step marked
"needs approval" waits for an explicit decision by the repository owners.

## 1. What was exposed

| Item | Value |
| --- | --- |
| File | `data/survey/du_food_survey_2026_responses.csv` (plus `data/survey/README.md`) |
| Content | 51 rows, 40 columns: exact submission time, department, hall, living status, daytime area and every other answer, including ratings of named real food places. Name column removed. |
| Why it is sensitive | 35 of 51 respondents are the only person with their combination of department, hall and living status. Together with the exact timestamp, most rows can be linked to a person by anyone who knows the respondents. |
| Introduced by | commit `2430c2b` ("data: publish the 51 survey responses without the name column"), 2026-12-08 |
| Where it is | `refs/heads/Sara` on the **public** remote `jubair` (`github.com/Jubair-Adib/MealMind`) |
| Where it is not | `jubair/main`, `jubair/feat/features-01-10`, PR #1 (`refs/pull/1/*`, head `076ea1b`), and every ref of the private remote `mastermind` (checked 2026-12-09 with `git ls-remote` and `git log -- <file>`) |
| Forks | 0 (GitHub API, 2026-12-09) |
| Local | the local branch `sara-remediation` is built on `Sara`, so its **history** still contains the blob even though its tree does not |

## 2. Immediate rule until this is resolved

- Do **not** push `sara-remediation` (or any branch built on `Sara`) anywhere: pushing it would
  copy the blob to another remote, including the private `mastermind`.
- Do **not** merge `Sara`/`sara-remediation` into `main` with a normal merge or fast-forward: that
  puts the blob into `main`'s history permanently.

## 3. Recommended fix (needs approval)

### Step A — build a clean branch without the blob (local, safe)

Rebuild the same changes on top of `main` so that no commit ever contains the CSV:

```bash
cd "/Users/farhanaalam/Code/IP Project/MealMind"
git switch -c sara-clean main
git cherry-pick 076ea1b 8722768 b0ff96e
git cherry-pick -n 2430c2b                      # apply without committing
git rm -q --cached -r data/survey && rm -rf data/survey
git commit -C 2430c2b                           # same message/author, without the CSV
#   (edit the message afterwards to say "aggregate only"; author stays Sara)
git cherry-pick 46de74a 0b059e7
git cherry-pick <remediation commits from sara-remediation>
git log --all --oneline -- data/survey/du_food_survey_2026_responses.csv   # check: only Sara/sara-remediation
git diff sara-remediation sara-clean --stat                                # check: empty
```

Then run the full verification suite on `sara-clean`. Authorship of Sara's commits is kept.

Alternative: a single **squash merge** of `sara-remediation` into `main`. That also keeps the blob
out of `main`, but it collapses Sara's six commits into one.

### Step B — remove the public copy (needs approval: rewrites a published branch)

One of these, run by someone with push rights to `jubair`:

1. `git push --force-with-lease=Sara:0b059e7 jubair sara-clean:Sara` — replace `Sara` with the
   clean history; or
2. `git push jubair --delete Sara` — delete the branch once its content lives on `main`.

Then delete the local `sara-remediation` branch and the remote-tracking ref.

### Step C — GitHub caches and dangling commits (needs the repository owner)

Force-pushing or deleting a branch does not erase the old commits immediately: `2430c2b` stays
fetchable by its SHA (and visible in GitHub's UI and API caches) until GitHub garbage-collects
it. Follow GitHub's "Removing sensitive data from a repository" guidance:

- ask GitHub Support to remove cached views and dangling commits for `Jubair-Adib/MealMind`,
  giving the commit `2430c2b` and the file path;
- confirm there are still no forks or pull requests that reference the commit.

### Step D — people and local copies

- Ask everyone who fetched `Sara` (at least Sara, Jubair and Farhana) to delete local branches
  and any downloaded copies of the CSV, and to re-fetch after Step B
  (`git fetch --prune`, `git branch -D Sara`).
- The team should decide whether respondents need to be told. The form text kept in the
  repository does not mention publishing individual answers, and the consent wording is not in
  the repository (`consent_text_in_repository: false`).

## 4. Already done on `sara-remediation` (no approval needed)

- The CSV and its README are removed from the tree.
- `make survey-build` no longer writes any row-level file.
- The committed summary has small-cell suppression (summary version 2).
- `scripts/check-git-hygiene.sh` (part of `make audit`) fails if a committable spreadsheet file
  contains the survey's question columns.
- The `CLAUDE.md`/`AGENTS.md` policy again forbids publishing row-level responses, with or
  without names.
