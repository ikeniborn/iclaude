# Delivery Flow

Verify the request against the current task-ledger topic, workflow, scope and stage before acting.
Start 01 only for new default development or an explicit request.
Require an explicit stage request for each transition, including returns for fixes.
Never infer authorization from a hook, file read or shell text.
On restart, resume only unfinished work. Report a confirmed outcome and stop.
After each result, explain the evidence, blockers and next permitted request in Russian. Stop.

## Delivery identity
Map DEV and PROD branches to the project's documented delivery targets. Record the PR/MR, commit, build or artifact identity and environment for each applicable check. Resolve missing target mappings before delivery. Never create an environment or assume permission to publish.
A failed entry check leaves the previous evidence intact. Record the reason and the required corrective action. Distinguish an unattempted deployment from a failed deployment. If a fix changes the accepted version, invalidate dependent approvals and checks. Require evidence of equivalent content for changed merge SHAs. Reuse unaffected checks with valid fingerprints.
## Preserve evidence and recover safely

Use the existing task page and its five sections. Preserve unrelated fields and keep exactly one lifecycle. Stage results never replace lifecycle values.

| Existing section | Flow data |
|---|---|
| Current State | Workflow, stage, last confirmed result, delivery scope, revision and pending delivery |
| TODO | Blockers, required approvals and missing entry evidence |
| Subtasks | Existing decomposition, dependencies and client-specific slice identifiers |
| Evidence | Business goals, observed results, issue register, approval scope, checks, fingerprints and delivery links |
| Changelog | Links to the first and active history segments |

Keep up to 20 events per linked segment. Record decisions, failures and gate results with stable event keys. Preserve iclaude slice identifiers. Save evidence and history before confirming the result in Current State. On interruption, reconcile all three records before retrying. An incomplete write cannot authorize the next stage.

Use the current revision and section hash before each section mutation. On conflict, reread and reconcile once. Before recording success, confirm that the topic, active stage and revision still match the evidence. Stop on another conflict or a contradictory decision. On outage, retain redacted evidence in the existing spool and mark completion-pending. Restore the exact binding, replay missing events in order, verify persistence and acknowledge only confirmed entries. Recheck the delivered version before resuming. Never replay a deployment during recovery.


## Evaluate risk and business impact

Track ID, description, evidence, impact, likelihood, risk, status, fix and verification for each issue. Use the original matrix.

| Impact / likelihood | High | Medium | Low |
|---|---|---|---|
| Critical | Critical | Critical | High |
| High | High | High | Medium |
| Medium | High | Medium | Low |
| Low | Medium | Low | Low |

Block acceptance on Critical, High or prohibited risks. Resolve Medium issues or document rationale, residual risk, owner and follow-up link. Treat Low issues proportionately. Keep optional improvements separate. Never defer mandatory criteria as improvements.

Carry the expected effect from 01 through review and DEV delivery. From 04 through 07, show expected versus observed results in plain Russian in the ledger and response. Label missing data and distinguish DEV observations from PROD outcomes. For technical work, explain the operational effect.


## Enforce human checkpoints

The parent owns investigation, architecture, detailed specifications, mock selection, code and test review, verification, local commits, authorized task records, approvals and gate verdicts. Use a read-only consultant only in 01 before selecting a solution. Separate consultation from operator sessions. When `icodex-mcp` or `iclaude-mcp` is available and permitted, delegate clearly specified mechanical work to an operator as an optimization tool.
- Delegate deterministic code from a detailed specification, scoped fixes after parent root-cause confirmation, unit or regression tests and parameterized edge cases from an explicit list, mechanical pre-checks by code or scripts (syntax, linters, read-only diff and scope checks, cache-free targeted tests) and routine documentation formatting.
- Require operator read-only checks to return only the reproducible command or script and raw output without subjective verdicts.
- Never delegate review (`icodex_review`), mock selection, risk judgment, acceptance verdicts, secrets, PII or live operations.
- Verify every operator edit and check independently against `git diff`, executed tests and original evidence.
If a consultant or operator is unavailable, perform permitted work locally without retry loops.

Obtain explicit approval for each covered push, PR/MR creation, merge, deployment, rollback, external publication or irreversible operation. Check the target, version and scope before acting. Stage invocation alone grants none of these permissions. If publication is pending in 01, preserve the local work and withhold Review Ready. Stop dependent actions on unclear requirements or failed mandatory checks.

Use the canonical task_spool.py event_id. Include a stable hash of the non-secret stage, attempt and operation in evidence.hashes. Reuse it for retries of the same event. Deduplicate by event_id before replay.
