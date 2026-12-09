# Survey responses in Git history: remediation record

Status (2026-12-09): **the sanitized history is merged into `main` (merge commit `ec670ae`) and
`main` is pushed to both remotes with normal fast-forward pushes.** The public copy of the
original `Sara` branch still exists on `jubair`; removing it (Steps B–D) waits for a separate,
explicit approval by the repository owners. Nothing has been force-pushed, deleted or
garbage-collected.

## 1. What was exposed

| Item | Value |
| --- | --- |
| Row-level file | `data/survey/du_food_survey_2026_responses.csv` (plus `data/survey/README.md`): 51 rows, 40 columns — exact submission time, department, hall, living status, daytime area and every other answer, including ratings of named real food places. Name column removed. |
| Why it is sensitive | 35 of 51 respondents were the only person with their combination of department, hall and living status; with the exact timestamp most rows could be linked to a person by anyone who knows the respondents. |
| Aggregate summary v1 | `services/api/src/mealmind_api/modules/survey/data/du_food_survey_2026_summary.json` and `docs/SURVEY.md` as first committed published per-wave figures. Wave 1 (22) differed from the report's public pilot figures (first 21) by one respondent, so subtracting them revealed that person's answers. They also listed groups of 1–2 respondents. |
| Code comment | `services/api/src/mealmind_api/modules/survey/analysis.py` used a real respondent's exact submission time as a format example. |
| Original commits | `8722768b4151c3e70eab689ed5dbcf6184309438` (summary v1, `SURVEY.md`, comment), `b0ff96e6818c2f047b0573fce0a116962a3eebe2`, `2430c2bf1d4613e0ffd50377408fa1fef3a2d1da` (adds the CSV), `46de74aba2783e768ea68cb5317220760f2216e2`, `0b059e767416fe46d0123ece7bfb9fc7131decbe` (all carry the v1 summary and the comment; the last three also the CSV) |
| Still public at | `refs/heads/Sara` on the **public** remote `jubair` (`github.com/Jubair-Adib/MealMind`), head `0b059e7`; GitHub may also serve the commits above by SHA from caches |
| Not affected | `076ea1b` (the first feature commit; also the head of PR #1 and of `feat/features-01-10`) contains none of the above. The private remote `mastermind` never received any affected commit. Forks: 0 |
| Local copies | branch `sara-remediation` and the remote-tracking ref `jubair/Sara` (and the reflog) still reach the affected commits on the maintainer's machine |

## 2. Done

**Step A — clean history (completed 2026-12-09).** `sara-clean` was rebuilt from `main`
(`8ecc986`) by replaying every commit with its original author, author e-mail, author date and
message, while:

- leaving out `data/survey/` in every commit;
- using the final disclosure-controlled summary (version 3) and `SURVEY.md` wherever those files
  appear;
- replacing the real timestamp in the `analysis.py` comment with a fictional one;
- adding a "Rebuilt on 2026-12-09 …" note (with the original commit id) to each changed message.

| Original | Rebuilt | Author |
| --- | --- | --- |
| `076ea1b` | `851db70` (identical tree) | Sandra-Sara |
| `8722768` | `1a5f90b` | Sandra-Sara |
| `b0ff96e` | `a0737d0` | Sandra-Sara |
| `2430c2b` | `bd84e6b` | Sandra-Sara |
| `46de74a` | `5e6c480` | Sandra-Sara |
| `0b059e7` | `6120956` | Sandra-Sara |

The remediation commits follow (`9cd724c` … `e224642`, author Farhana Alam). Sara's original
messages, including their existing `Co-Authored-By` trailers, are kept unchanged apart from the
added note. `sara-clean` was merged into `main` with `--no-ff` as `ec670ae`.

**Verification (2026-12-09).** Over every commit and every file version reachable from `main`:
no survey CSV blob, no `data/survey/` path, no earlier summary or `SURVEY.md` version, no real
submission timestamp, no per-wave figures, no survey export file, no secret pattern, no value of
a local `.env` secret, no `.env` file, no personal phone number; e-mail addresses are test
placeholders (`example.com`, `mealmind.test`, generic `du.ac.bd`/`gmail.com` addresses in
validation tests). Apart from the sanitized files, each rebuilt commit is identical to its
original. Images carry no EXIF/XMP/PNG text metadata.

**Prevention.** `make survey-build` writes only the aggregate summary; disclosure control (k = 5
for identifying characteristics and subgroups, secondary suppression, waves by size and dates
only) is tested on the committed file; `scripts/check-git-hygiene.sh` (part of `make audit`)
fails if a committable spreadsheet file carries the survey's question columns; `CLAUDE.md` and
`AGENTS.md` forbid publishing row-level responses in any form.

## 3. Remaining cleanup (each step needs a separate approval)

Never push `sara-remediation` or any other branch built on the original `Sara`.

### Step B — replace the public `Sara` branch

Run by someone with push rights to `jubair`. The lease makes the push fail if `Sara` has moved
since it was checked (`0b059e7`):

```bash
cd "/Users/farhanaalam/Code/IP Project/MealMind"
git fetch jubair
git rev-parse jubair/Sara    # must print 0b059e767416fe46d0123ece7bfb9fc7131decbe
git push --force-with-lease=refs/heads/Sara:0b059e767416fe46d0123ece7bfb9fc7131decbe \
  jubair sara-clean:refs/heads/Sara
git ls-remote jubair refs/heads/Sara    # must print the sara-clean commit
```

Alternative: delete the branch instead (`git push jubair --delete Sara`), since its content is
on `main`.

### Step C — close PR #1 (superseded)

PR #1 (`feat/features-01-10` → `main`, head `076ea1b`) has exactly the tree of `851db70`, which is
part of `main`, so all of its changes are merged.

```bash
gh pr close 1 -R Jubair-Adib/MealMind --comment "Superseded: these changes are on main as \
851db70 (same tree as 076ea1b), merged with the reviewed follow-up work in ec670ae."
```

Deleting the `feat/features-01-10` branch afterwards is optional and also needs approval.

### Step D — GitHub cached commits

After Step B, the original commits are unreferenced but may stay viewable by SHA until GitHub
garbage-collects them. The repository owner (Jubair-Adib) should send GitHub Support a request
such as:

> Subject: Remove cached sensitive commits from Jubair-Adib/MealMind
>
> We removed personal survey data from the public repository Jubair-Adib/MealMind. The branch
> that contained it (`Sara`) has been force-pushed to a sanitized history. Please remove cached
> views and run garbage collection for these now-unreferenced commits, which contain
> re-identifiable survey responses (`data/survey/du_food_survey_2026_responses.csv`) and survey
> aggregates that allow re-identification:
>
> - 8722768b4151c3e70eab689ed5dbcf6184309438
> - b0ff96e6818c2f047b0573fce0a116962a3eebe2
> - 2430c2bf1d4613e0ffd50377408fa1fef3a2d1da
> - 46de74aba2783e768ea68cb5317220760f2216e2
> - 0b059e767416fe46d0123ece7bfb9fc7131decbe
>
> The repository has no forks. No open pull request references these commits (PR #1 points to
> 076ea1bc4596be6fe0df90e2a0ae989813951dbb, which is not affected).

### Step E — local copies and people

After Step B (destructive locally, needs approval):

```bash
git branch -D sara-remediation
git fetch --prune jubair                        # updates jubair/Sara to the clean history
git reflog expire --expire=now --all && git gc --prune=now
git cat-file -e 2430c2bf1d4613e0ffd50377408fa1fef3a2d1da 2>/dev/null && echo "still present" || echo "removed locally"
```

- Ask Sara and Jubair (and anyone else who fetched `Sara`) to delete their local `Sara` branch
  and any copies of the CSV, then `git fetch --prune`. The raw export belongs only in the
  git-ignored `data/raw/survey/`.
- The team decides whether respondents should be told. The form text in the repository does not
  mention publishing individual answers, and the consent wording is not in the repository.
