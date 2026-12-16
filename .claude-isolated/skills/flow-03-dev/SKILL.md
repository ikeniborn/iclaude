---
name: flow-03-dev
description: Merge and deliver a reviewed Flow change to DEV on explicit request.
---

# 03 DEV delivery

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require DEV Ready for the exact reviewed change. Verify CI, target, mergeability and delivery prerequisites.
2. Require explicit approval for both merge and DEV deployment. Record missing approval as a blocker before acting.
3. Merge through the PR/MR. Verify content equivalence. Deploy the identified artifact using the project procedure.
4. Check the running version, startup logs, dependencies, health and critical smoke paths against the expected effect.
5. Report DEV Deployed only for a matching healthy build with passing smoke checks.
   For unsuccessful deployment, startup or smoke checks, report DEV Deploy Failed.
6. Record failures and recovery steps. Verify any authorized retry separately.
