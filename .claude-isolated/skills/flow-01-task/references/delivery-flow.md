# Delivery Flow

Verify the request against the current task-ledger topic, workflow, mode, scope and stage before acting.
Start 01 only for new default development or an explicit request.
Require an explicit stage request for each transition, including returns for fixes.
Never infer authorization from a hook, file read or shell text.
On restart, resume only unfinished work. Report a confirmed outcome and stop.
After each result, explain the evidence, blockers and next permitted request in Russian. Stop.

## Modes and economy
Choose the complexity mode (`Lite` or `Full`), delivery scope (`PROD` or `DEV-only`) and whether deferred `05` audit is needed in 01 and record them in the task page.
- `Lite` (bounded bugfix, config or ≤ 1–2 services without architecture, schema or PII changes): skip external consultation, skip `baseline PROD`, skip heavy resource tables, use a compact 3–5 line rollback checklist, and auto-close in 03 (`DEV-only`) or 04 (`PROD`).
- `Full` (new feature, architecture, migration or measurable business impact): record `baseline PROD`, optional read-only consultation in 01, full `PROD Runbook`, and optional deferred `05` audit when a real observation window (days/weeks) is needed.

Keep iWiki and context light: perform 1 read and 1 batched task-page update per stage (`Lifecycle: in-progress` until closure, `Lifecycle: done` at `Closed`, `wiki_lint` on 01, 03 and closure). Update affected working documentation pages on closure when behavior or architecture changed. Keep the topic open until all documentation, GWT, GitHub/GitLab wiki and issue reconciliations succeed; never mark `Closed` on a synchronization failure. Suggest compacting or starting a fresh session after 02 and 03 because durable state lives in iWiki.

## Delivery identity
Map DEV and PROD branches to the project's documented delivery targets. Record the PR/MR, commit, build or artifact identity, release mode (`direct` vs `backport`) and environment for each applicable check. Resolve missing target mappings before delivery. Never create an environment or assume permission to publish.
For `PROD` tasks, run a read-only `git fetch` and check branch divergence (`git rev-list --left-right --count <release>..<dev>`) plus touched and imported file deltas (`git diff --stat <release>..<dev> -- <files>`) in 01 and 03 so `backport` is detected early and new code avoids `dev-only` dependencies missing on the release branch.
A failed entry check leaves the previous evidence intact. Record the reason and the required corrective action. Distinguish an unattempted deployment from a failed deployment. If a fix changes the accepted version, invalidate dependent approvals and checks. Require evidence of equivalent content for changed merge SHAs. Reuse unaffected checks with valid fingerprints.

## Preserve evidence and recover safely

Use the existing task page and its five sections. Preserve unrelated fields and keep exactly one lifecycle. Stage results never replace lifecycle values.

| Existing section | Flow data |
|---|---|
| Current State | Workflow, mode (`Lite`/`Full`), stage, last confirmed result, delivery scope, release mode (`direct`/`backport`), revision and pending delivery |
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

Block acceptance on Critical, High or prohibited risks. Resolve Medium issues or document rationale, residual risk, owner and follow-up link. Treat Low issues proportionately. Keep optional improvements separate. Never defer mandatory criteria as improvements. Never treat an unverified hypothesis as a confirmed defect; state preliminary risk and verification method when evidence is missing.

Capture the expected effect in plain Russian in 01 ("что хотим получить") and compare expected versus observed results at closure (03 for `DEV-only`, 04 or 05 for `PROD`); restate on intermediate stages only if intent changed. Label missing data and distinguish DEV observations from PROD outcomes. For technical work, explain the operational effect.

## Enforce human checkpoints

The parent may investigate, implement, test, commit locally and maintain authorized task records. Use a read-only consultant only in 01 (`Full` or explicit request) before selecting a solution; never consult on 02–05 or for code review. Separate consultation from operator sessions. Use optional mechanical operator delegation (`icodex-mcp` or `iclaude-mcp`) only for genuinely large deterministic code/test batches where available, permitted and appropriate; never proxy routine reads, small edits or iWiki updates through an operator. Keep secrets, live access, approvals, risk judgments and verdicts with the parent. Verify operator output independently. Never delegate live actions or secrets. If a consultant or operator is unavailable, perform permitted work locally without retry loops.

Obtain explicit approval for each covered push, PR/MR creation, merge, deployment, tag publication, rollback, external publication, code graph rebuild or irreversible operation. Check the target, version and scope before acting. Stage invocation alone grants none of these permissions. If publication is pending in 01, preserve the local work and withhold Review Ready. Stop dependent actions on unclear requirements or failed mandatory checks.

Use the canonical task_spool.py event_id. Include a stable hash of the non-secret stage, attempt and operation in evidence.hashes. Reuse it for retries of the same event. Deduplicate by event_id before replay.
