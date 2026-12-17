---
name: flow-05-audit
description: Optional post-release PROD effect audit after an observation window, followed by topic closure.
---

# 05 PROD effect audit and closure

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require `PROD: Success (Audit Pending)` (or confirmed `PROD: Success`) for the running release after the agreed observation window. Preserve every attempt and bind observations to the final deployed version.
2. Check health, errors, regressions, side effects and unresolved risks over the observation window.
3. Report `Audit: Passed` only if all mandatory technical checks pass; report `Failed` for any known mandatory failure, otherwise `Not Verified` for insufficient evidence.
4. Compare each goal with its baseline and threshold, citing measurements, window, source and limitations.
5. Report `Effect: Achieved` for verified attainment, `Partially Achieved` for measured partial progress, `Not Achieved` for a confirmed miss without progress, or `Not Verified` for missing measurements. Summarize mandatory goals separately from optional goals and never infer effect from technical success.
6. Record deviations and corrective actions. Require a renewed DEV-to-PROD release cycle and new audit after any authorized release correction.
7. Close only when `Audit: Passed` and all mandatory goals are verified (otherwise record blockers and keep open): check code graph freshness against the release branch (`wiki_code_status`) and require explicit user approval before rebuilding directly via `iwiki-local` from the release branch, preserve GWT obligations, update affected working docs and `domain-changelog`, record the plain Russian business summary, reconcile GitHub/GitLab wiki and issue records with required authorization, run guarded repository cleanup, verify final history, empty spool and clean `task-page lint`, and set Closed with lifecycle done.
