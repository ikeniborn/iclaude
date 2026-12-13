---
name: git-workflow
description: Git workflow for this environment — dev-<topic> branches, sibling worktrees, Conventional Commits, and PR/MR integration. Use at topic start, after merge, before closure, when creating a branch, committing, pushing, or opening a PR, or when the user says "commit", "create branch", "open PR", "fix commit message".
user-invocable: false
# version: 3.2.0
# tags: git, branch, worktree, commit, conventional-commits, pull-request
---

# Git Workflow

Follow **Branch Workflow** in `AGENTS.md`. Never commit, merge or push directly to the base.

## Mode 1 — start or resume a topic

1. Resolve the canonical lowercase kebab-case topic from the task page.
   At every Git topic start, including read-only work, create a sibling worktree without confirmation.
   Apply this rule regardless of the number of existing branches.
2. Default to the repository's main branch.
   If other long-lived branches exist and the choice is unknown, ask for the base and PR/MR target.
3. Identify the primary checkout from the first record below.
   Run administration commands there, even when starting from another worktree.

```bash
git worktree list --porcelain
```

```bash
base="<base-branch>"
branch="dev-<topic>"
root="$(git rev-parse --show-toplevel)"
worktree="$(dirname "$root")/$(basename "$root")-$branch"
git fetch origin --prune
git branch --all --list "$branch" "remotes/origin/$branch"
git worktree list --porcelain
```

Stop on a failed fetch or an unavailable base.
Check the task history and provider for the current branch generation before reusing a name.
If the previous PR/MR merged, run Mode 4 on any remnants first.
For a reopened topic, always create a fresh branch and worktree from the updated base.
Never resume the merged checkout or reuse a previous merge as evidence for the new branch.

For a new topic with a free branch name and path, create both atomically.

```bash
git worktree add --no-track -b "$branch" "$worktree" "origin/$base"
```

For the same active unmerged topic, reuse its verified worktree.
If the verified local branch lacks a worktree, attach it with the following command.

```bash
git worktree add "$worktree" "$branch"
```

If only the verified active remote branch exists, restore it in the sibling worktree.

```bash
git worktree add --track -b "$branch" "$worktree" "origin/$branch"
```

On conflicting ownership, another checkout, an occupied path or uncertain history, stop and report the conflict.
Never fall back to in-place work.
Before any topic work, verify the registered path and branch.
Run all edits, tests, commits and review updates in this worktree only.

```bash
git worktree list --porcelain
cd "$worktree" && test "$(git rev-parse --show-toplevel)" = "$worktree" && test "$(git branch --show-current)" = "$branch"
```

If worktrees created outside VS Code do not show up there, tell the user to enable
detection in VS Code settings:

```json
{
  "scm.repositories.explorer": true,
  "git.detectWorktrees": true,
  "git.detectWorktreesLimit": 50
}
```

## Chain completion only

Skip this step for startup, intermediate commits, direct work and LoEn.
After result reconciliation, run this check before completing a chain task.
Use the verified topic worktree root and set `topic` to the canonical ledger topic.

```bash
python3 "$CLAUDE_CONFIG_DIR/hooks/chain-gate.py" --finish "$topic"
```

On any failure, stop completion.
Check the intent approval, accepted continuation and document links.
Run `check-chain result` on the intent for `execute` or the plan for `full`.
Retry the completion check after correcting the evidence.
Obtain separate approval for publication.

## Mode 2 — commit and push

Repeat the Mode 1 path and branch checks before staging. Stop on any mismatch.

```bash
git branch --show-current      # must be dev-<topic>, never the main branch
git status
git add -- <files>
git diff --staged
git commit -m "<message>"
git push -u origin "$(git branch --show-current)"
```

Message format — Conventional Commits, types from `../_shared/commit-types.json`
(`feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `perf`, `style`):

```text
<type>(<scope>)?<!>?: <subject ≤72 chars, imperative>

<body — why, not what; wrap at 100>

<footers: Fixes #123 / BREAKING CHANGE: …>

Co-Authored-By: <the co-author line your harness specifies>
```

Take the co-author line from the harness instructions of the current session — it names
the model actually producing the commit. Never copy a model name out of this file or out
of an older commit.

Breaking changes: `!` after the type/scope **and** a `BREAKING CHANGE:` footer describing
the migration.

## Mode 3 — open a PR or MR

After an authorized push, use the selected target and the repository's provider.
Use only the applicable command.

```bash
gh pr create --base "<target>" --head "$(git branch --show-current)" --title "<title>" --body "<body>"
```

```bash
glab mr create --target-branch "<target>" --source-branch "$(git branch --show-current)" --title "<title>" --description "<body>"
```

Follow the repository template. Include the reason, changes, verification and task links.
Have the parent record the provider, request ID, source repository, branch, head SHA and target in the task ledger.
Update the recorded SHA after review pushes.
Keep the branch and worktree until the PR/MR has merged.
Never merge locally or treat a closed, unmerged request as merged.

## Mode 4 — clean up merged branches

After a confirmed merge, inspect the merged topic immediately.
Before every topic closure, inspect all local and remote `dev-*` branches and all registered worktrees.
Run from the primary checkout after leaving the topic directory.

List local branches and worktrees once. Query each remote directly, including remotes with restricted fetch refspecs.
If a query fails, report an incomplete sweep and defer deletion for affected candidates.

```bash
git for-each-ref --format='%(refname) %(objectname)' 'refs/heads/dev-*'
git worktree list --porcelain
git remote
```

For each name returned by `git remote`, run this read-only check.

```bash
remote="<remote-name>"
git ls-remote --heads "$remote" 'refs/heads/dev-*'
```

Group candidates by source repository and full branch ref.
Keep same-named branches from different repositories separate.
Match a local branch to its recorded source using the ledger or verified upstream.
If ownership is ambiguous, keep the branch and its worktree.
Refresh the intended target from the verified target repository before checking merge evidence.

1. Require a merged PR/MR for this repository, source branch, exact final head SHA and intended target.
   Verify the current generation against the ledger or provider history.
   Check all pages of open requests for the source branch.
   Never rely on ancestry alone. A new branch can already be contained in the base.
   For squash and rebase merges, verify the provider's integration commit in the fetched target.
2. Require each existing local and remote tip to match the verified head SHA.
   Protect base branches, active sessions, open requests and reused names.
   If any evidence is missing or conflicting, retain the candidate and report why.
3. Inspect the registered worktree path for that branch.
   Protect the primary checkout, locked or missing worktrees and any tracked, untracked or ignored work.
   Never remove an unrelated directory or use force to bypass a check.

Reset the variables for each candidate. Substitute values from that candidate's verified records only.
Use the short branch name and the final full head SHA from the merged PR/MR.
Leave absent resources unset. Stop this candidate if any check fails.

```bash
unset branch head worktree remote
branch="<dev-topic>"
head="<merged-request-head-sha>"
git check-ref-format "refs/heads/$branch"
[[ "$branch" =~ ^dev-[a-z0-9]+(-[a-z0-9]+)*$ && "$head" =~ ^([0-9a-f]{40}|[0-9a-f]{64})$ ]]
```

For a registered worktree, use the exact path paired with `refs/heads/$branch` in the inventory.
Require empty status output before removal.

```bash
worktree="<registered-absolute-path>"
test "$(git -C "$worktree" symbolic-ref HEAD)" = "refs/heads/$branch"
test "$(git -C "$worktree" rev-parse HEAD)" = "$head"
git -C "$worktree" status --porcelain --untracked-files=all --ignored
```

For a remote branch, select only the verified source remote.
Require exactly one push URL matching the PR/MR source repository.
Skip mirrors, unrelated remotes and destinations without deletion authority.

```bash
remote="<verified-source-remote>"
git remote get-url --push --all "$remote"
git ls-remote --heads "$remote" "refs/heads/$branch"
```

Recheck provider state and tip equality immediately before removal.
Run the following steps separately. Skip absent resources. Stop this candidate on any failure.

1. Remove only the verified clean worktree.

```bash
git worktree remove "${worktree:?}"
```

2. Check the inventory again. If any worktree still uses the branch, stop.
   Delete the local ref only if its tip still matches.

```bash
git worktree list --porcelain
git update-ref -d "refs/heads/${branch:?}" "${head:?}"
```

3. Delete only the verified remote ref with an explicit lease on its tip.

```bash
git push --force-with-lease="refs/heads/${branch:?}:${head:?}" "${remote:?}" ":refs/heads/${branch:?}"
```

Prune stale worktree metadata only after checking that no unrelated registration will be removed.
Repeat the inventory to confirm deletions.
Report removed, absent, retained and failed resources with reasons to the parent.
Never delete a fresh or unmerged branch merely because the topic is closing.

## Safety rules

```yaml
NEVER:
  - commit, merge, or push directly to master/main/prod — PR/MR only
  - force push a shared branch (--force-with-lease on your own branch only)
  - commit secrets or credentials (.env, keys, tokens)
  - use --no-verify
  - amend or rebase commits that are already pushed to a shared branch
  - create a branch outside the dev-<topic> pattern
  - create a worktree inside the repository root
  - delete a branch that is unmerged, has an open PR/MR, or has a dirty worktree
  - use git branch -D to bypass a failing merge check

ALWAYS:
  - verify the current branch before staging (git branch --show-current)
  - review the staged diff before committing (git diff --staged)
  - explain "why" in the commit body for non-trivial changes
  - reference the issue when fixing one (Fixes #123)
  - branch from an up-to-date base (git fetch origin <base> first)
```

## Examples

### Feature on a fresh branch

```bash
git fetch origin master
git worktree add --no-track -b dev-user-authentication ../myproject-dev-user-authentication origin/master
cd ../myproject-dev-user-authentication
# … implement …
git add app/api/auth.py app/services/jwt_service.py tests/test_auth.py
git commit -m "feat(api): add user authentication endpoint

JWT-based login: email/password credentials return an access token.
Verified: pytest tests/test_auth.py -q → 12 passed.

Co-Authored-By: <harness co-author line>"
git push -u origin dev-user-authentication
gh pr create --base master --head dev-user-authentication \
  --title "feat(api): add user authentication endpoint" --body "…"
```

### Parallel work in a sibling worktree

Use a separate sibling for each topic.

```bash
git fetch origin master
git worktree add --no-track -b dev-sql-injection-fix ../myproject-dev-sql-injection-fix origin/master
cd ../myproject-dev-sql-injection-fix
```

```bash
git add app/api/auth.py
git commit -m "fix(security): prevent SQL injection in the auth endpoint

Replace string concatenation with a parameterized query.

Fixes #456

Co-Authored-By: <harness co-author line>"
git push -u origin dev-sql-injection-fix
```

### Breaking change

```bash
git commit -m "feat(api)!: change the transaction response format

Return transactions nested under data with pagination metadata.

BREAKING CHANGE: clients must read response.data instead of the bare array.
Migration guide: docs/migration/v2-api.md

Co-Authored-By: <harness co-author line>"
```

## Changelog

### 3.2.0

- Require sibling worktrees, PR/MR integration and verified cleanup after merge and before closure.

### 3.1.0

- Added Mode 4: delete a merged `dev-*` branch and its worktree, gated on four checks —
  merged into the base, no commits outside it, no open PR, clean worktree.
- Added the VS Code worktree-detection settings, moved here out of `CLAUDE.md`.
- Safety rules now forbid deleting an unmerged branch and bypassing the check with
  `git branch -D`.

### 3.0.0

- Aligned with `CLAUDE.md`: mandatory `dev-<topic>` branches, sibling worktrees at
  `../<project>-<branch>`, PR-only integration, base-branch question for repositories with
  long-lived branches.
- Added the PR mode (`gh pr create`); removed the delegation to the non-existent
  `pr-automation` skill and the `structured-planning` / `validation-framework` PHASE
  pipeline that no longer exists.
- Removed the dead `@shared:GIT-CONVENTIONS.md` / `@shared:TOON-REFERENCE.md` references
  and the TOON output schema; commit types now come from `../_shared/commit-types.json`.
- Co-author line is taken from the harness instead of a hard-coded model name.
