---
name: flow-05-audit
description: Optional post-release PROD effect audit after an observation window, followed by topic closure.
---

# 05 PROD effect audit and closure

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require `PROD: Success (Audit Pending)` (or confirmed `PROD: Success`) for the running release after the agreed observation window. Preserve every attempt and bind observations to the final deployed version.
2. Check health, errors, regressions, unexpected positive/negative side effects and unresolved risks over the observation window. Never treat absence of logged errors as proof of absence of defects.
3. Report `Audit: Passed` only if all mandatory technical checks pass; report `Failed` for any known mandatory failure, otherwise `Not Verified` for insufficient evidence.
4. Compare each goal with its baseline and threshold, citing measurements, window, source and limitations.
5. Report `Effect: Achieved` for verified attainment, `Partially Achieved` for measured partial progress, `Not Achieved` for a confirmed miss without progress, or `Not Verified` for missing measurements. Summarize mandatory goals separately from optional goals and never infer effect from technical success. For `Partially Achieved` or `Not Achieved`, explain root causes (unconfirmed hypothesis, external factors, limitations) and practical next steps.
6. Record deviations and corrective actions. Require a renewed DEV-to-PROD release cycle and new audit after any authorized release correction.
7. Close only when `Audit: Passed` and all mandatory goals are verified (otherwise record blockers and keep open): confirm the delivered change is on the release branch (allowing later unrelated commits) and check code graph freshness (`wiki_code_status`), requiring explicit user approval before rebuilding directly via `iwiki-local` from the release branch. Before closing, preserve GWT obligations, update affected working docs and `domain-changelog`, reconcile GitHub/GitLab wiki (keeping the plain Russian `PROD` business passport at the top) and issue records with required authorization (never close deferred defects as fixed), verify all links and keep the topic open on any sync failure. Only after verified sync, run guarded repository cleanup, record completion date and the plain Russian business passport (without technical jargon: `PROD` scope, direct comparison of 01 intent vs verified PROD outcome, root causes of any deviations, unexpected side effects and practical next steps) in iWiki and the closing response, verify final history, empty spool and clean `task-page lint`, and set Closed with lifecycle done.
