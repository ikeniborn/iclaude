---
name: flow-04-dev-test
description: Accept the running DEV build and prepare the PROD runbook on explicit request.
---

# 04 DEV acceptance

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. Require DEV Deployed. Match the running build to the delivery evidence.
2. Plan checks against the original goals. Obtain explicit approval before external changes or destructive tests.
3. Perform live review of user journeys, edge cases, permissions, error handling, logs and related regressions.
4. Compare expected and observed DEV results. Register risks. After authorized fixes and redelivery, repeat affected checks.
5. Record the accepted build. Prepare the PROD runbook with prerequisites, deployment steps, owners, smoke checks,
   monitoring signals, stability window, rollback criteria, restoration procedure and verification.
6. Report PROD Ready only for verified mandatory criteria, acceptable risks and a complete runbook. Otherwise report Not Ready.
