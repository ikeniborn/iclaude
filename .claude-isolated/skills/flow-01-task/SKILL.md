---
name: flow-01-task
description: Start a new default development task (Lite/Full) or explicitly revisit Flow implementation.
---

# 01 Task

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Read project documentation and existing solutions. Reproduce the symptom when applicable.
2. Select mode (`Lite` or `Full`), scope (`PROD` or `DEV-only`) and whether deferred `05` audit is needed.
   Record plain Russian business intent, mandatory and optional goals, and (`Full` + `PROD`) baseline, thresholds, observation window and data sources.
3. For `PROD` scope, fetch remotes and run `git rev-list --left-right --count` plus `git diff --stat` between release and DEV branches for touched and imported files. Record `direct` vs `backport` and avoid `dev-only` dependencies missing on the release branch.
4. Compare alternatives for compatibility, cost, risk and recovery. In `Full` (or on explicit request), seek permitted independent read-only advice before deciding; skip in `Lite`. Verify advice independently and resolve material ambiguities with the user.
5. Implement in the isolated topic worktree. Test changed behavior and affected callers. Self-review the diff.
6. Batch-update the task page (`Lifecycle: in-progress`) and docs with checks, fingerprints, residual risks and checks reserved for later stages; run `task-page lint`.
7. With explicit publication approval, push and open PR/MR against the agreed target.
8. Require passing local checks, current documentation and an open PR/MR for Review Ready.
   Otherwise preserve local work and report Review Not Ready.
