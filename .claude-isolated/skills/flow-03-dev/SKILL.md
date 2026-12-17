---
name: flow-03-dev
description: Merge, deploy and accept a reviewed Flow build on DEV; prepare PROD Runbook or auto-close DEV-only tasks.
---

# 03 DEV delivery and acceptance

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require DEV Ready for the exact reviewed revision. Verify CI, target, mergeability, branch protection and delivery prerequisites.
2. Require explicit approval for merge and DEV deployment. Record missing approval as a blocker before acting.
3. Merge through the PR/MR, run guarded worktree cleanup after merge, verify content equivalence and deploy the identified artifact using the project procedure. Read actual CI/deploy logs rather than relying on pipeline status alone; record the delivered `commit SHA`, artifact/image identity, applied migrations and DEV configuration/flags.
4. Verify the running version, startup logs, health, adjacent connectivity and critical smoke paths. On deployment or startup failure, record the delivery failure cause and move directly to step 5 without substituting acceptance for deploy diagnostics.
   Before running acceptance, define the verification plan (scenarios, roles, data; load/limits in `Full`); never weaken criteria to pass tests. Allow `N/A` only for pre-justified non-applicability and never for mandatory criteria. Perform live DEV acceptance against 01 goals and 02 fixes (confirming review fixes did not weaken intended behavior): user journeys, edge cases, permissions, data integrity, error handling, logs, regressions and (where applicable in `Full`) performance/resources and DEV rollback readiness. Record reproducible commands and evidence.
5. Register risks. After authorized fixes, review and redelivery, expand review/tests on material design changes and re-verify all mandatory acceptance criteria on the final DEV build.
6. Branch by delivery scope:
   - For `PROD` scope: recheck release-to-DEV branch divergence (`git rev-list --left-right --count` and `git diff --stat`) to confirm `direct` vs `backport`, prepare the PROD runbook (compact 3–5 line rollback checklist in `Lite`; full runbook with prerequisites, steps, checks, window and rollback in `Full`), batch-update the task page, run `task-page lint`, and report PROD Ready only for verified mandatory criteria, acceptable risks and a complete runbook. Otherwise report Not Ready. Suggest compacting or a fresh session before 04 if context is heavy.
   - For explicit `DEV-only` scope (auto-closure): require passing DEV deploy, smoke and acceptance with verified PR/MR evidence and no blocking risks (otherwise report Not Ready and keep open). Do not rebuild the release code graph (refresh stale wiki links only if needed). Before closing, update affected working docs and GWT specs when applicable, reconcile GitHub/GitLab wiki and issue records with required authorization (never close deferred defects as fixed), verify link consistency and keep the topic open on any sync failure. Only after verified sync, run guarded repository cleanup, record completion date and plain Russian business summary (`DEV-only`), verify final history, empty spool and clean `task-page lint`, and set Closed with lifecycle done.
