---
name: flow-05-prod
description: Release an accepted Flow build to PROD on explicit request.
---

# 05 PROD release

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require PROD Ready, the runbook and proven artifact equivalence to the accepted DEV build.
2. With explicit approval, create a separate release PR/MR or verify the existing one before reuse.
   Apply the project release label. Preserve CI, security checks and deployment controls.
3. Require explicit approval for merge, tag publication and PROD deployment. Follow the runbook.
   Verify the merged content. Stop on any unverified change and request renewed DEV acceptance.
   Create a unique release tag for the approved revision. Never move an existing tag.
   On retry, reconcile the PR/MR, tag, digest and running version before resuming unfinished actions.
   Deploy the verified artifact. Confirm the running version and record the release identity.
4. Check functionality, service health, errors and resource trends throughout the stability window.
5. Compare expected and observed PROD results. If rollback criteria apply, obtain explicit rollback approval before restoration.
6. Preserve every attempt and its final version. Apply the first matching outcome below.

- After completed authorized rollback, report Rolled Back. Identify the restored version and report its verification results.
- For known deployment or mandatory acceptance failure, report Failed.
- After deployment with insufficient mandatory evidence and no known failure, report Not Verified.
- Require all mandatory checks and stability throughout the observation window for PROD: Success.
