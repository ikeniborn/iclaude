---
name: flow-02-review
description: Review the exact Flow revision on explicit request before DEV delivery.
---

# 02 Review

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require Review Ready and verify the open PR/MR, target, head revision, goals and check results.
2. Review the full diff independently. Check contracts, data integrity, access boundaries, failure recovery, regressions and missing tests.
3. Apply the shared risk matrix. Record each issue with reproducible evidence and verify any deferral.
4. Correct in-scope defects in isolation. Recheck fixes, affected callers and the final diff. Obtain approval before publishing fixes.
5. Require matching reviewed and published revisions, passing checks and no blocking risks for DEV Ready.
   Otherwise report DEV Not Ready. Leave merging to 03.
