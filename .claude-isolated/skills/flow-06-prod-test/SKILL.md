---
name: flow-06-prod-test
description: Audit technical health and business effects after an explicit Flow PROD audit request.
---

# 06 PROD audit

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require PROD: Success for the running release. Preserve every attempt and bind observations to the final deployed version.
2. Check health, errors, regressions, side effects and unresolved risks over the agreed window.
3. Report Audit: Passed only if all mandatory technical checks pass. Report Failed for any known mandatory failure.
   Otherwise report Not Verified for insufficient evidence.
4. Compare each goal with its baseline and threshold. Cite measurements, window, source and limitations.
5. Report Effect: Achieved for verified attainment, Partially Achieved for measured partial progress,
   Not Achieved for a confirmed miss without progress, or Not Verified for missing measurements.
6. Summarize mandatory goals separately from optional goals. Never infer effect from technical success.
7. Record deviations and corrective actions. Require a new audit after any authorized release correction.
