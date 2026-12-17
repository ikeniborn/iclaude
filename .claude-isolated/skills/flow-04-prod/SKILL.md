---
name: flow-04-prod
description: Release an accepted Flow build to PROD (direct or backport), verify safely and auto-close or hand off to optional audit.
---

# 04 PROD release and closure

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require PROD Ready, the runbook and proven content equivalence to the accepted DEV build (if the approved revision is already live with matching marker, record the existing tag instead of redeploying). Exclude any unverified changes; if unverified changes enter the release set, return to 03 instead of releasing.
2. Select the delivery mode explicitly:
   - `direct` (no unverified DEV commits ahead of release): with explicit approval, create a separate release PR/MR with the project release label while preserving mandatory security checks and deployment controls; never delete long-lived branches.
   - `backport` (DEV diverged from release): create an isolated `dev-<topic>-prod` worktree from the updated release branch and `cherry-pick` task commits. If conflicts, `--abort` or manual release-branch edits occur, run focused tests and linters on `dev-<topic>-prod` and document the exact DEV-to-release delta in the separate release PR/MR before merge; apply skip-test release labels (`prod-deploy-only`) only when cherry-pick is clean or focused local tests pass (otherwise run full CI in the PR/MR).
3. Require explicit approval for merge, unique release tag (`Never move an existing tag`) and PROD deployment. Follow the runbook, verify merged content, read actual deploy logs, confirm running version, artifact identity and release marker, and run guarded cleanup for merged backport worktrees.
4. Perform safe non-destructive PROD verification, separating DEV-only checks from mandatory PROD checks: health, errors in affected and dependent services, data integrity, regressions, feature-flag state (active vs dark-launched), live read-only UI/API checks and stability window. If rollback criteria apply, obtain explicit rollback approval, restore the prior release and verify health of the restored version before moving to fixes.
5. Preserve full history of every deployment attempt and apply the first matching outcome:
   - After completed authorized rollback with verified restored version, report Rolled Back with restored version and verification evidence.
   - For known deployment or mandatory acceptance failure, report Failed.
   - After deployment with insufficient mandatory evidence and no known failure, report Not Verified.
   - Require all mandatory checks and stability for PROD: Success.
6. Only on PROD: Success, branch by audit need:
   - Auto-closure (default for `Lite` and tasks without a multi-day observation window): confirm the delivered change is present on the release branch (allowing later unrelated commits) and check code graph freshness (`wiki_code_status`); require explicit user approval before rebuilding directly via `iwiki-local` from the release branch (never from DEV or via an operator). Before closing, preserve GWT obligations, update affected working docs and `domain-changelog` when applicable, reconcile GitHub/GitLab wiki (keeping the plain Russian `PROD` business passport at the top) and issue records with required authorization (never close deferred defects as fixed), verify all links and keep the topic open on any sync failure. Only after verified sync, run guarded repository cleanup, record completion date, feature-flag state and the plain Russian business passport (without technical jargon: `PROD` scope, what we wanted, what we built, verified live outcome with feature-flag and rollback/hotfix context, limitations and next steps) in iWiki and the closing response, verify final history, empty spool and clean `task-page lint`, and set Closed with lifecycle done.
   - Deferred audit (`Full` tasks requiring an observation window): batch-update the task page and report `PROD: Success (Audit Pending)` with the plain Russian launch business summary (what already works in PROD, feature-flag state, rollback/limitation impact, and metrics deferred to 05). Wait for an explicit 05 request.
