---
review:
  spec_hash: 02539f6ad4cccfa5
  last_run: '2026-12-16'
  phases:
    structure:
      status: passed
    coverage:
      status: passed
    clarity:
      status: passed
    consistency:
      status: passed
  findings:
  - id: F-001
    phase: clarity
    severity: WARNING
    section: R1. Select the workflow
    section_hash: 42abf89b1e672a24
    fragment: last confirmed stage
    text: A restart could repeat a completed stage.
    fix: Resume only unfinished work and preserve the last confirmed outcome.
    verdict: fixed
    verdict_at: '2026-12-16'
  - id: F-002
    phase: clarity
    severity: WARNING
    section: R2. Install native skills and guard transitions
    section_hash: 800daea4bcca7fc5
    fragment: observable mismatches
    text: The stage evidence available to hooks was unclear.
    fix: Limit comparison to identifiable skill invocations and defer missing context to the parent.
    verdict: fixed
    verdict_at: '2026-12-16'
  - id: F-003
    phase: clarity
    severity: WARNING
    section: R3. Apply the delivery gates
    section_hash: 89efa8222ac88680
    fragment: 'PROD: Success'
    text: The status list omitted the distinction between known failure and missing evidence.
    fix: Specify outcome precedence, stability evidence and the two independent audit dimensions.
    verdict: fixed
    verdict_at: '2026-12-16'
  - id: F-004
    phase: clarity
    severity: WARNING
    section: R4. Preserve evidence and recover safely
    section_hash: 86135d70d3088c25
    fragment: reread and reconcile once
    text: Concurrent progress could invalidate evidence during a retry.
    fix: Recheck the topic, active stage and revision before recording success.
    verdict: fixed
    verdict_at: '2026-12-16'
  - id: F-005
    phase: clarity
    severity: WARNING
    section: R6. Enforce human checkpoints
    section_hash: 13753cf8c8fd0eda
    fragment: optional operator
    text: The consultation fallback was implicit.
    fix: Allow independent assessment when the consultant is unavailable.
    verdict: fixed
    verdict_at: '2026-12-16'
chain:
  intent: docs/superpowers/intents/2026-12-16-antigravity-flow-port-intent.md
---
# Delivery Flow for icodex and iclaude

**Status:** approved

[Approved intent](../intents/2026-12-16-antigravity-flow-port-intent.md) · body `0ce821485f8b91cc`

## Scope and ownership

Both clients ship the same seven-stage contract from Antigravity's delivery-flow plugin. Each repository owns its installed copy and tests. Users need no Antigravity installation, shared checkout or additional service.

The shared instructions select a workflow. Each skill owns one stage and its acceptance evidence. The parent agent owns iWiki writes and decisions. Hooks check observable requests and tool events. They cannot establish deployment success, business impact or user authorization from a command name alone.

Embedding the whole procedure in the startup rules would load all seven stages on every request. A separate workflow engine would duplicate ledger state. Keep routing in startup rules and load only the selected skill and its shared reference.

## R1. Select the workflow

1. Distinguish an ordinary question from project work. Answer conversational questions without creating a topic.
2. Resolve the project and canonical topic through the existing binding and ledger rules. Check for an active task before choosing a default.
3. For an existing topic, restore its recorded workflow and current stage. Resume unfinished work only. If the stage has a confirmed result, report it and wait for an explicit stage request. Never repeat a completed operation on restart. Preserve active LoEn protections and chain approvals. If an explicit request conflicts with that workflow, ask before switching. Never infer a new route from missing legacy fields.
4. For a new task, honor explicit direct, chain or LoEn selection. Preserve Codex's explicit `@topic` direct entry. Keep the existing chain intent and continuation gates and LoEn checkpoints.
5. For a new development task without an override, select Flow and enter 01. A later-stage request without a qualifying task stops with the missing prerequisite.
6. Apply existing worktree isolation before repository edits. Preserve the verified pair on resume. Ordinary follow-up text can continue the current stage only.

**Acceptance A1.** Both clients route an unqualified new development request to 01. Explicit alternatives and existing tasks retain their workflows. Questions, ambiguous resumes and invalid stage requests start no new stage.

## R2. Install native skills and guard transitions

| Component | icodex | iclaude |
|---|---|---|
| Startup rules | `.codex-isolated/AGENTS.md` and the existing home sync | `.claude-isolated/AGENTS.md` through the existing `CLAUDE.md` link |
| Skill entry | `.codex-isolated/skills/<name>/SKILL.md` via `$<name>` | `.claude-isolated/skills/<name>/SKILL.md` via `/<name>` |
| Hook wiring | Home hooks merge and profile wiring | Isolated settings and existing hook merge |

Keep skill instructions in English and responses in Russian. Package shared gates, risk rules and operator limits beside the skills as a non-invocable reference. Preserve user-owned paths and report discovery conflicts. Keep managed home generation idempotent. Update the existing task-mode assertions and usage guides with the new default.

Use UserPromptSubmit to recognize deliberate native stage requests. Exclude examples, quoted commands and ordinary mentions. Scope transient request context to the client session, project and topic. Discard stale context on a new request or scope change. If the hook lacks a verified topic, defer the topic check to the parent. Never guess a topic from the current branch. Do not retain raw prompts or secrets. Preserve existing direct, chain, LoEn and safety hooks.

At PreToolUse, compare an explicit requested stage with the target of an observable Flow skill invocation. Reject a different stage. A generic file read or shell call does not identify a stage. If the event cannot identify the stage, the parent must verify the request and current ledger record before dependent work. Do not infer consent from shell text. Do not treat hook context as durable state. Hooks never write iWiki or advance a stage. Stop after reporting a result. Require an explicit user request for another stage, including a return for fixes.

**Acceptance A2.** Both generated homes discover exactly one of each name below. Repeated setup preserves unrelated hooks. Quoted examples, stale requests, mismatched topics and a previous success cannot start another stage. Missing context never grants an operation.

## R3. Apply the delivery gates

Map DEV and PROD branches to the project's documented delivery targets. Record the PR/MR, commit, build or artifact identity and environment for each applicable check. Resolve missing target mappings before delivery. Never create an environment or assume permission to publish.

| Skill | Required evidence and work | Result |
|---|---|---|
| flow-01-task | Capture user impact, mandatory and optional goals, baseline and measurement criteria. Compare solutions, seek permitted independent advice, implement in isolation, test and self-review. Record the approved publication and open PR/MR. | Review Ready or Review Not Ready |
| flow-02-review | Verify Review Ready and the reviewed revision. Review the diff, contracts, regressions and risks. Correct issues and verify affected checks on the final revision. Leave merging to 03. | DEV Ready or DEV Not Ready |
| flow-03-dev | Require DEV Ready for the selected change. Verify approvals, merge through review, deploy to DEV and check the running version, service health and smoke results. | DEV Deployed or DEV Deploy Failed for an unsuccessful deployment or startup |
| flow-04-dev-test | Require DEV Deployed. Test user journeys and regressions on DEV. Review live behavior, verify fixes and record the accepted build. Prepare the PROD runbook with prerequisites, deployment, monitoring and rollback criteria. | PROD Ready or Not Ready |
| flow-05-prod | Require PROD Ready, runbook, authorized release and equivalence to the accepted build. Verify the release PR/MR, unique tag and deployed version. Check service health and functionality. | PROD: Success, Rolled Back, Failed or Not Verified |
| flow-06-prod-test | Require PROD: Success. Compare production observations against the baseline, agreed window and mandatory goals. Check side effects, service health and unresolved risks. Report each goal separately. | Audit: Passed, Failed or Not Verified. Effect: Achieved, Partially Achieved, Not Achieved or Not Verified |
| flow-07-done | Verify the applicable closure path, final change set, evidence, remaining risks and follow-up links. Complete required synchronization and cleanup checks. | Closed only on success. Otherwise keep the topic open with the blocker. |

Apply these result rules after admission.

- At 01, require current documentation, an open PR/MR and passing local checks. Identify checks reserved for later stages.
- At 05, record Rolled Back after a completed authorized rollback. Identify the restored version and report its verification results. Record Failed for a known deployment or mandatory acceptance failure without a completed rollback. Use Not Verified only after deployment when mandatory evidence is missing and no failure is known. Require all mandatory checks and stability throughout the runbook observation window for PROD: Success.
- At 06, report Failed for a known mandatory audit failure and Not Verified for insufficient evidence. Require all mandatory technical checks for Passed. Compare each goal against its recorded threshold. Distinguish partial progress, a confirmed miss and unavailable measurements. Track unmet optional goals separately.
- At 05 and 06, preserve every attempt and bind results to the final deployed version.

A failed entry check leaves the previous evidence intact. Record the reason and the required corrective action. Distinguish an unattempted deployment from a failed deployment. If a fix changes the accepted version, invalidate dependent approvals and checks. Require evidence of equivalent content for changed merge SHAs. Reuse unaffected checks with valid fingerprints.

**Acceptance A3.** For each row, identical success and failure fixtures yield the same decision in both clients. Missing evidence, changed artifacts and failed mandatory checks block advancement. A failed gate never dispatches a remediation stage automatically. Exercise every 05 status, both 06 verdict dimensions and restart after a confirmed result.

## R4. Preserve evidence and recover safely

Use the existing task page and its five sections. Preserve unrelated fields and keep exactly one lifecycle. Stage results never replace lifecycle values.

| Existing section | Flow data |
|---|---|
| Current State | Workflow, stage, last confirmed result, delivery scope, revision and pending delivery |
| Next actions (existing second section) | Blockers, required approvals and missing entry evidence |
| Subtasks | Existing decomposition, dependencies and client-specific slice identifiers |
| Evidence | Business goals, observed results, issue register, approval scope, checks, fingerprints and delivery links |
| Changelog | Links to the first and active history segments |

Keep up to 20 events per linked segment. Record decisions, failures and gate results with stable event keys. Preserve iclaude slice identifiers. Save evidence and history before confirming the result in Current State. On interruption, reconcile all three records before retrying. An incomplete write cannot authorize the next stage.

Use the current revision and section hash before each section mutation. On conflict, reread and reconcile once. Before recording success, confirm that the topic, active stage and revision still match the evidence. Stop on another conflict or a contradictory decision. On outage, retain redacted evidence in the existing spool and mark completion-pending. Restore the exact binding, replay missing events in order, verify persistence and acknowledge only confirmed entries. Recheck the delivered version before resuming. Never replay a deployment during recovery.

**Acceptance A4.** A restart, write conflict, duplicate replay and partial write preserve prior history. The same event appears once. No transition or closure succeeds against missing or inconsistent evidence. A legacy task resumes without migration.

## R5. Evaluate risk and business impact

Track ID, description, evidence, impact, likelihood, risk, status, fix and verification for each issue. Use the original matrix.

| Impact / likelihood | High | Medium | Low |
|---|---|---|---|
| Critical | Critical | Critical | High |
| High | High | High | Medium |
| Medium | High | Medium | Low |
| Low | Medium | Low | Low |

Block acceptance on Critical, High or prohibited risks. Resolve Medium issues or document rationale, residual risk, owner and follow-up link. Treat Low issues proportionately. Keep optional improvements separate. Never defer mandatory criteria as improvements.

Carry the expected effect from 01 through review and DEV delivery. From 04 through 07, show expected versus observed results in plain Russian in the ledger and response. Label missing data and distinguish DEV observations from PROD outcomes. For technical work, explain the operational effect.

**Acceptance A5.** Matrix fixtures cover every cell. An unresolved High issue blocks acceptance. An incomplete Medium deferral fails review. Passing technical checks alone cannot prove a mandatory effect.

## R6. Enforce human checkpoints

The parent may investigate, implement, test, commit locally and maintain authorized task records. Use a read-only consultant only in 01 before selecting a solution. Separate consultation from operator sessions. Use icodex-mcp or iclaude-mcp only where available, permitted and appropriate. Operators may gather reproducible facts and perform scoped mechanical work. Keep secrets, live access, approvals, risk judgments and verdicts with the parent. Verify operator output. If a consultant or operator is unavailable, perform permitted work locally without retry loops.

Obtain explicit approval for each covered push, PR/MR creation, merge, deployment, rollback, external publication or irreversible operation. Check the target, version and scope before acting. Stage invocation alone grants none of these permissions. If publication is pending in 01, preserve the local work and withhold Review Ready. Stop dependent actions on unclear requirements or failed mandatory checks.

**Acceptance A6.** Simulated requests without matching approval produce no external side effect. A DEV approval cannot authorize PROD or rollback. Unavailable consultation does not block independent assessment. Operator failure cannot grant access or determine a verdict.

## R7. Close the correct delivery scope

- For PROD, require the delivered change on the release target, matching tag, PROD: Success, audit Passed and verified achievement of all mandatory goals. Explain deviations on optional goals. Later unrelated commits need no whole-branch equality.
- For explicit DEV-only scope, require verified DEV delivery and PR/MR evidence. Accept PROD Ready after 04 or DEV Deployed after 03 with explicit permission to skip 04. Record that PROD deployment and effect remain unverified. Skip 05 and 06.
- For either path, reconcile iWiki, applicable GitHub or GitLab wiki and issue records with the required authorization. Preserve graph freshness and GWT obligations. Check graph status before requesting any required rebuild approval. Follow the repository's guarded cleanup rules. Verify final history, empty spool and task-page lint. Withhold Closed and lifecycle done until every applicable condition holds.

**Acceptance A7.** Exercise both DEV-only paths and the full PROD path. Reject a missing skip approval, unverified mandatory effect, stale release identity or failed final synchronization.

## Verification and rollout

Run A1–A7 against both isolated homes with temporary repositories, synthetic hook events and simulated integrations. Compare decisions, evidence and refusals across clients. Check native discovery separately from instruction text. Include a transcript walkthrough for judgments outside hook visibility. Do not exercise live deployments for these tests.

Run focused routing, ledger and hook checks first. Run the existing workflow regression checks and each full suite once on the final stable inputs. Preserve syntax checks, GWT bindings, graph maintenance and verification evidence. Update the current routing guidance when the new behavior ships.

If rollout fails, restore the prior managed instructions and hook configuration through review. Preserve user-owned files and existing iWiki history. Leave interrupted Flow tasks pending explicit reconciliation.

## Acceptance (from intent)

- A new development task starts at flow-01-task unless the user selects another supported workflow. Existing tasks resume their recorded workflow.
- Both clients expose flow-01-task, flow-02-review, flow-03-dev, flow-04-dev-test, flow-05-prod, flow-06-prod-test and flow-07-done through native invocation.
- Each stage reports its original success or failure status and stops. A subsequent stage requires an explicit user command and its entry conditions.
- Users can close an explicitly DEV-only task after stage 03 or 04 without a PROD deployment.
- The iWiki topic records stage decisions, evidence and history. Users can compare the expected business effect with verified results and identify unverified claims.
- Done when: Both clients expose all seven names and produce matching gate decisions for equivalent successful and failed stage cases.
- Done when: Checks in both clients demonstrate default entry, explicit alternatives, resume, manual transitions, DEV-only closure and blocked unapproved operations.
- Done when: Stage records preserve expected and observed effects, evidence and history. The health checks show no regressions.
