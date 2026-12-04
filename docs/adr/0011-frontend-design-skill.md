# ADR 0011 — Frontend Design skill (vendored, audited)

- Status: accepted (Phase 8, 2026-12-03)
- Context: Phase 8 redesigns the interface. The team asked for Anthropic's official
  *frontend-design* Claude Code skill, used as design guidance and installed locally.

## Source

| Item | Value |
| --- | --- |
| Repository | <https://github.com/anthropics/skills> (path `skills/frontend-design`) |
| Commit | `6e83444ffacecd38b93d1be8381967de84a427f6` (2026-12-01, GitHub-verified signature) |
| Owner check | GitHub API: owner `anthropics`, type Organization, verified domain anthropic.com |
| License | Apache License 2.0 (`LICENSE.txt`, shipped unchanged) |
| Installed at | `.claude/skills/frontend-design/` (project-local; nothing global) |
| Files | `SKILL.md` sha256 `d91970639e9f5c37682ac7ab60094d35f1c7c1f38d731bd56396563aee10c1d3`; `LICENSE.txt` sha256 `0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594` |

## Procedure

1. Sparse, shallow, blob-filtered `git clone` into `.tmp/skill-audit/` (inside the repository,
   gitignored); checkout limited to `skills/frontend-design`.
2. The package holds exactly two files, `SKILL.md` and `LICENSE.txt`. Both were read in full.
3. Only those two files were copied into `.claude/skills/frontend-design/`. No other repository
   content was installed.

## Audit findings

- **No scripts or executables.** Both files are plain text (Markdown and ASCII). There are no
  shell, Python or JS snippets meant to be run.
- **No network, credential or system access.** The skill gives no instructions to fetch URLs,
  run commands, read secrets or change files outside a project.
- **No hidden content.** No non-printable or obfuscated characters (checked with `grep` for
  control characters).
- **In scope.** The content is design guidance only: grounding a design in its subject, type
  and layout principles, a list of "generated-design" tells, a plan → review → build → critique
  process, restraint, accessibility floor and copywriting. It contains nothing unrelated.
- **No dependency change.** No npm, Python or tool dependencies were added.

## Decision

Keep the skill vendored at the audited commit. To update it, repeat the procedure above, record
the new SHA and the diff review here, and never pull it automatically.
