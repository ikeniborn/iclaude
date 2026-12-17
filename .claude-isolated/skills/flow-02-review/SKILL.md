---
name: flow-02-review
description: Review the exact Flow revision on explicit request before DEV delivery.
---

# 02 Review

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require Review Ready and verify the open PR/MR, target, head revision, mode, scope, goals and check results.
2. Review the full diff and adjacent callers independently without external review tools or consultation. Check contracts, business intent preservation, data integrity, access boundaries, failure recovery, performance, maintainability, regressions, missing tests and (for `backport` PROD tasks) absence of `dev-only` imports missing on the release branch.
3. Apply the shared risk matrix. Record each issue with reproducible evidence and verify any deferral.
4. Correct confirmed in-scope blocking defects in isolation. You may delegate well-specified mechanical fixes, regression tests from an explicit case list and code-based pre-checks to an available operator tool (`minimal` profile), but never delegate code or test review or mock selection. Recheck fixes, tests, affected callers and the final diff independently; repeat full review if fixes materially change the design. With explicit approval, push fixes to the PR/MR branch and confirm the published `commit SHA` matches the reviewed head.
5. Batch-update the task page and PR/MR. In the response, briefly confirm preserved business intent from 01 (explain compromises in plain Russian if review fixes altered the original intent). Require matching reviewed and published revisions, passing checks and no blocking risks for DEV Ready.
   Otherwise report DEV Not Ready. Leave merging to 03; suggest compacting or a fresh session before 03 if context is heavy.
