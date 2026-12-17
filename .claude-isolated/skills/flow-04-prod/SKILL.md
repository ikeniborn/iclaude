---
name: flow-04-prod
description: Release an accepted Flow build to PROD (direct or backport), verify safely and auto-close or hand off to optional audit.
---

# 04 PROD release and closure

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require PROD Ready, the runbook and proven content equivalence to the accepted DEV build (if the approved revision is already live with matching marker, record the existing tag instead of redeploying).
2. Select the delivery mode explicitly:
   - `direct` (no unverified DEV commits ahead of release): with explicit approval, create a separate release PR/MR with the project release label; never delete long-lived branches.
   - `backport` (DEV diverged from release): create an isolated `dev-<topic>-prod` worktree from the updated release branch and `cherry-pick` task commits. If conflicts, `--abort` or manual release-branch edits occur, run focused tests and linters on `dev-<topic>-prod` and document the exact DEV-to-release delta in the separate release PR/MR before merge; apply skip-test release labels (`prod-deploy-only`) only when cherry-pick is clean or focused local tests pass (otherwise run full CI in the PR/MR).
3. Require explicit approval for merge, unique release tag (`Never move an existing tag`) and PROD deployment. Follow the runbook, read actual deploy logs, confirm the running version and release marker, and run guarded cleanup for merged backport worktrees.
4. Perform safe non-destructive PROD verification (health, errors, live UI/API reads, stability window). Obtain explicit rollback approval if rollback criteria apply.
5. Preserve every attempt and apply the first matching outcome:
   - After completed authorized rollback, report Rolled Back with restored version and verification evidence.
   - For known deployment or mandatory acceptance failure, report Failed.
   - After deployment with insufficient mandatory evidence and no known failure, report Not Verified.
   - Require all mandatory checks and stability for PROD: Success.
6. Only on PROD: Success, branch by audit need:
   - Auto-closure (default for `Lite` and tasks without a multi-day observation window): check code graph freshness against the release branch (`wiki_code_status`); require explicit user approval before rebuilding directly via `iwiki-local` from the release branch (never from DEV or via an operator). Preserve GWT obligations, update affected working docs and `domain-changelog` when applicable, record the plain Russian business summary, reconcile GitHub/GitLab wiki and issue records with required authorization, run guarded repository cleanup, verify final history, empty spool and clean `task-page lint`, and set Closed with lifecycle done.
   - Deferred audit (`Full` tasks requiring an observation window): batch-update the task page with the launch business summary and report `PROD: Success (Audit Pending)`. Wait for an explicit 05 request.
