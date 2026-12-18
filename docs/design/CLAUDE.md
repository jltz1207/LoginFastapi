# docs/design/ conventions

These rules override `docs/CLAUDE.md` for files in `docs/design/` where they differ.

## What belongs here

`docs/design/` holds documents that track work: implementation plans and code reviews with fix items.
`progress.md` is a free-form task list across plans.

- Walkthroughs, explanations, and learning notes go elsewhere in `docs/`, even when a plan produced them.
- Session handoffs do not belong here. Put a still-relevant decision in the plan it affects.
- Unlike the rest of `docs/`, Claude may create and update plans here while working on them; `docs/CLAUDE.md`'s "不要主動修改" rule does not apply to this folder.

## Status lives in frontmatter

All plans sit flat in `docs/design/` (no status subfolders). Every plan starts with YAML frontmatter holding its status:

```markdown
---
status: in-progress
---

# <plan title>
```

| `status` | Use when |
|---|---|
| `backlog` | Written, but no work has started |
| `in-progress` | Work on the plan is actively underway |
| `deferred` | Some parts are done and the rest is paused |
| `finished` | Every part is done |

- New plans start as `in-progress`, or `backlog` if no work will start yet.
- When a plan's status changes, edit the `status` value only. Do not move the file, and do not auto-commit.
- The frontmatter `status` is the only source of truth for status. A `> 狀態：…` line in the body may give detail (which items are done), but must not contradict it.
- List plans by status: `grep -l "^status: in-progress" docs/design/*.md`.
- Links between plans are same-folder: `./<file>.md`. Links to other docs go up one level: `../vectorstore/<file>.md`.

## File naming

- Code reviews start with `review-`, e.g. `review-meta-branch-20261015.md`. Other plans have no prefix.
- Use `-` between words, never `_`.

### Date suffix

Same rule as `docs/CLAUDE.md`:

- Every plan ends with the date it was last written or updated: `<name>-YYYYMMDD.md`.
- Updating a plan's content: rename it to today's date with `git mv`, then search `docs/`, `app/`, `migrations/`, `CLAUDE.md`, and `README.md` for links to the old filename and fix them.
- Changing only `status`, only the provenance table (below), or only link paths is not a content update, so it does not change the date.

## Record provenance in a table

Every plan has a provenance table right below its `#` title, so you can trace who wrote it, when, where the work happened, and which Claude sessions hold the discussion behind it. It is the only metadata block under the title (status goes in the frontmatter above the title): do not repeat these fields in a `>` line.

```markdown
# <plan title>

| | |
|---|---|
| Author | `Jason` |
| Created | 2026-10-14 |
| Branches | `worktree-feature-add-workers` |
| Base commit | `a73f407` |
| Sessions | `87e29356-dcaa-4caf-b2ab-a5fa2305fe52` |
```

| Field | Meaning |
|---|---|
| Author | The git author name exactly as git records it, in backticks — never typed by hand or taken from `git config user.name`. For an existing plan, it is the author of the commit that first added the file (`git log --follow --diff-filter=A --format=%an -- <file> \| tail -1`; follow it back through earlier paths such as `plans/<status>/` and `docs/plans/`). For a new plan, it is the name part of `git var GIT_AUTHOR_IDENT`, which includes git's `HOSTNAME\user` fallback (e.g. `LAPTOP-I592N3QF\user`) on a machine without `user.name`. Claude's involvement is recorded by Sessions, not here. |
| Created | The date the plan was first written, `YYYY-MM-DD`. For a code review, the review date. It never changes; the filename's date suffix is the last-updated date. |
| Branches | The branch the plan was created on, first. Append a branch when work on the plan moves to another one (e.g. a new worktree). |
| Base commit | Short SHA of `HEAD` when the plan was created. Worktree branches are deleted after merge, so this is the anchor that outlives the branch name. |
| Sessions | Claude Code session IDs that created or substantially changed the plan, oldest first. Resume one with `claude --resume <id>`. |

- Put multiple values in one cell, separated by `<br>`, oldest first.
- Write `—` when a value is unknown or empty. Never guess.
- Do not add a Status row: the frontmatter `status` is the only source of truth for status.
- When creating a plan, fill the rows from `git var GIT_AUTHOR_IDENT`, `git branch --show-current`, `git rev-parse --short HEAD`, and `echo $CLAUDE_CODE_SESSION_ID`.
- When a later session makes more than a typo fix, append its session ID (and its branch, if new).
- Session transcripts are local to one machine and are deleted after `cleanupPeriodDays` (default 30 days), so a session ID may stop resolving. Record decisions in the plan itself; the session ID is only a pointer to extra context.
