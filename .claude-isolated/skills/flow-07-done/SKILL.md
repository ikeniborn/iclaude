---
name: flow-07-done
description: Close an explicitly requested Flow topic within its verified delivery scope.
---

# 07 Closure

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Verify the final change set, review links, delivery identity and remaining risks. Link follow-up work.
2. Compare expected and observed effects. Select exactly one authorized path.

- For PROD, require the delivered change on the release target, matching tag, PROD: Success,
  Audit: Passed and verified achievement of all mandatory goals. Explain optional deviations.
  Allow later unrelated commits on the target.
- For explicit DEV-only scope, require verified DEV delivery and PR/MR evidence.
  Require PROD Ready after 04 or DEV Deployed after 03 with explicit permission to skip 04.
  Skip 05 and 06. Record that PROD deployment and effect remain unverified.

3. Reconcile iWiki, applicable GitHub or GitLab wiki and issue records with the required authorization.
4. Check graph freshness before requesting required rebuild approval. Preserve GWT obligations.
5. Run guarded repository cleanup. Record removals, skips and failures.
6. Verify final history, empty spool and clean task-page lint. Recheck lint after the final write.
7. Require all applicable conditions for Closed and lifecycle done. Keep failed synchronization open and record the blocker.
