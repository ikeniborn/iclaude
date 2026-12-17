---
name: flow-03-dev
description: Merge, deploy and accept a reviewed Flow build on DEV; prepare PROD Runbook or auto-close DEV-only tasks.
---

# 03 DEV delivery and acceptance

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require DEV Ready for the exact reviewed revision. Verify CI, target, mergeability, branch protection and delivery prerequisites.
2. Require explicit approval for merge and DEV deployment. Record missing approval as a blocker before acting.
3. Merge through the PR/MR, run guarded worktree cleanup after merge, verify content equivalence and deploy the identified artifact using the project procedure. Read actual CI/deploy logs rather than relying on pipeline status alone.
4. Verify the running version, startup logs, health and critical smoke paths, then perform live DEV acceptance against 01 goals and 02 fixes: user journeys, edge cases, permissions, error handling, logs and regressions (and performance/resource targets where applicable in `Full`).
5. Register risks. After authorized fixes, review and redelivery, repeat affected checks on the final DEV build.
6. Branch by delivery scope:
   - For `PROD` scope: recheck release-to-DEV branch divergence (`git rev-list --left-right --count` and `git diff --stat`) to confirm `direct` vs `backport`, prepare the PROD runbook (compact 3–5 line rollback checklist in `Lite`; full runbook with prerequisites, steps, checks, window and rollback in `Full`), batch-update the task page, run `task-page lint`, and report PROD Ready only for verified mandatory criteria, acceptable risks and a complete runbook. Otherwise report Not Ready. Suggest compacting or a fresh session before 04 if context is heavy.
   - For explicit `DEV-only` scope (auto-closure): require passing DEV deploy, smoke and acceptance with verified PR/MR evidence and no blocking risks (otherwise report Not Ready and keep open). Do not rebuild the release code graph (refresh stale wiki links only if needed). Update affected working docs, record the plain Russian business summary (`DEV-only`), reconcile GitHub/GitLab wiki and issue records with required authorization, run guarded repository cleanup, verify final history, empty spool and clean `task-page lint`, and set Closed with lifecycle done.
