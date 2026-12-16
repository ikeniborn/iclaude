---
workflow:
  route: chain
  continuation: full
review:
  intent_hash: "0ce821485f8b91cc"
  last_run: 2026-12-16
  phases:
    structure: {status: passed}
    completeness: {status: passed}
    clarity: {status: passed}
    consistency: {status: passed}
    alignment: {status: passed}
  findings:
    - id: F-001
      phase: alignment
      severity: WARNING
      section: Objective
      section_hash: "e0c7b5cf130194b2"
      fragment: "Make Antigravity Delivery Flow the default for new development tasks in icodex and iclaude."
      text: "The current icodex routing guide lists direct, chain and LoEn. The user explicitly selected Flow as the new default."
      fix: "Update routing guidance with the implementation. Preserve explicit routes and resume behavior."
      verdict: accepted
      verdict_at: 2026-12-16
---
# Intent: antigravity-flow-port

**Date:** 2026-12-16
**Status:** approved

## Objective

Make Antigravity Delivery Flow the default for new development tasks in icodex and iclaude. Give users the same delivery decisions and evidence across both clients.

## Desired Outcomes

- A new development task starts at flow-01-task unless the user selects another supported workflow. Existing tasks resume their recorded workflow.
- Both clients expose flow-01-task, flow-02-review, flow-03-dev, flow-04-dev-test, flow-05-prod, flow-06-prod-test and flow-07-done through native invocation.
- Each stage reports its original success or failure status and stops. A subsequent stage requires an explicit user command and its entry conditions.
- Users can close an explicitly DEV-only task after stage 03 or 04 without a PROD deployment.
- The iWiki topic records stage decisions, evidence and history. Users can compare the expected business effect with verified results and identify unverified claims.

## Health Metrics

- Zero lost task histories or unintended workflow changes in resume checks.
- Zero bypasses of existing quality, safety, worktree isolation, iWiki, GWT or code graph requirements.
- Zero unapproved external actions and zero automatic transitions after stage 01 starts.
- Zero repeated checks on unchanged relevant inputs with valid evidence. Reuse evidence to avoid duplicate token costs.

## Strategic Context

- Interacts with: users, both client launchers, native skills, iWiki, GWT, the code graph, GitHub and GitLab reviews and wikis, CI/CD, DEV and PROD.
- Interacts with: icodex-mcp and iclaude-mcp operators where supported.
- Priority trade-off: trust first, then speed, then token cost.

## Constraints

### Steering

- Follow the original delivery-flow skills and shared rules. Adapt tool calls to each client.
- Write skill instructions in English. Communicate with users in Russian.

### Hard

- Preserve explicit direct, chain and LoEn entry points and existing task continuity.
- Keep stage state in iWiki. Preserve existing outage and recovery rules.
- Add no mandatory external dependency.
- Preserve the original stage gates and the separation between operator evidence and human decisions.

## Autonomy Zones

- Full autonomy: Analyze the task, implement changes, run tests, make local commits and update the authorized iWiki topic.
- Guarded: Delegate only permitted operator tasks under Flow and project rules. Verify returned evidence before using it. Retain judgments with the primary agent.
- Proposal-first: Obtain explicit approval before pushing, opening a PR or MR, merging, deploying to DEV or PROD, rolling back or performing irreversible operations.
- No autonomy: Only the user may request the next stage or grant required approvals. A stage invocation alone grants no deployment permission.

## Stop Rules

- Halt if: A mandatory check fails or a requirement is unclear. Report the evidence and request clarification before dependent work.
- Escalate if: A required approval is missing or platform limits prevent equivalent enforcement.
- Done when: Both clients expose all seven names and produce matching gate decisions for equivalent successful and failed stage cases.
- Done when: Checks in both clients demonstrate default entry, explicit alternatives, resume, manual transitions, DEV-only closure and blocked unapproved operations.
- Done when: Stage records preserve expected and observed effects, evidence and history. The health checks show no regressions.
