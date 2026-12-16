---
result_check:
  verdict: needs_work
  source: plan
  plan_hash: "81bf9447a5e7a984"
  last_run: 2026-12-16
  reviewed: true
  docs_checked: true
review:
  plan_hash: 81bf9447a5e7a984
  last_run: '2026-12-16'
  phases:
    structure:
      status: passed
    coverage:
      status: passed
    dependencies:
      status: passed
    verifiability:
      status: passed
    consistency:
      status: passed
  findings:
  - id: F-001
    phase: dependencies
    severity: CRITICAL
    section: 'Task 5: Select the default workflow'
    section_hash: 98e17aba3632dcdb
    fragment: null
    text: Default routing preceded the skills and guards it invoked.
    fix: Install stages and guards first. Activate the default in task 5.
    verdict: fixed
    verdict_at: '2026-12-16'
  - id: F-002
    phase: coverage
    severity: WARNING
    section: 'Task 1: Capture evidence and review the change'
    section_hash: 772f77c61d06b06e
    fragment: null
    text: Fallback and recovery details lacked explicit task ownership.
    fix: Assign permission checks, fallback and durable event handling to the shared reference.
    verdict: fixed
    verdict_at: '2026-12-16'
  - id: F-003
    phase: verifiability
    severity: WARNING
    section: 'Task 4: Guard observable stage requests'
    section_hash: ca1e43752f987c97
    fragment: null
    text: The negative hook cases had ambiguous expected outcomes.
    fix: Specify refusal, pass-through and isolation cases.
    verdict: fixed
    verdict_at: '2026-12-16'
  - id: F-004
    phase: verifiability
    severity: WARNING
    section: 'Task 6: Verify delivered skills and document usage'
    section_hash: e4c30eedda9ce9cf
    fragment: null
    text: Synthetic events could be mistaken for native client coverage.
    fix: Capture discovery and dispatch separately. Record missing native evidence.
    verdict: fixed
    verdict_at: '2026-12-16'
  - id: F-005
    phase: dependencies
    severity: WARNING
    section: 'Task 7: Reconcile evidence across clients'
    section_hash: b56d507f30bab6da
    fragment: null
    text: Cross-client comparison lacked a joint readiness condition.
    fix: Wait for task 6 in both clients and keep missing observations pending.
    verdict: fixed
    verdict_at: '2026-12-16'
chain:
  intent: docs/superpowers/intents/2026-12-16-antigravity-flow-port-intent.md
  spec: docs/superpowers/specs/2026-12-16-antigravity-flow-port-design.md
---
# iclaude Delivery Flow Implementation Plan

> **For agentic workers:** Use executing-plans for inline execution after approval. Use subagent-driven-development only with explicit delegation authorization. Track steps with checkboxes.

**Goal:** Start new development tasks in Flow while preserving explicit workflow choices and existing tasks.

**Architecture:** Startup rules select the workflow. Seven native skills and one shared reference describe the gates. Hooks guard observable invocation mismatches. The parent reconciles evidence in iWiki.

**Tech Stack:** Markdown, Bash, Python 3 standard library and the existing JSON hook configuration.

**Spec:** [Approved design](../specs/2026-12-16-antigravity-flow-port-design.md) (`02539f6ad4cccfa5`). [Approved intent](../intents/2026-12-16-antigravity-flow-port-intent.md).

## Global Constraints

- Keep skill instructions in English and responses in Russian.
- Hooks never write iWiki or advance a stage.
- Require explicit approval for external or irreversible actions. A stage request cannot supply that approval.
- Keep user-owned paths and the existing hook, worktree, GWT and ledger protections intact.
- Use temporary homes, synthetic events and simulated integrations. Add no installation dependency on Antigravity.
- HUMAN CHECKPOINT. Require approval before execution. Do not push, open reviews, merge, publish, deploy, roll back or perform irreversible actions during this plan.
- For each local commit, stage only reviewed task files and inspect the staged diff. Keep approved checkboxes unchanged. Preserve the approved plan and record progress in the ledger.
- Treat every expected result below as a test target. Attach actual evidence only during execution.

## File ownership and inputs

Use `.claude-isolated/` as the root for skill, rule and hook paths below. Test and README paths are repository-relative. Run commands from the topic worktree.

Read the installed source under `~/.gemini/config/plugins/delivery-flow/` during the port. Compare each source skill and `rules/AGENTS.md` with the approved design. Remove host-specific assumptions when translating. Do not copy model pins, credentials or runtime files.

- Create `skills/flow-01-task/SKILL.md` in task 1.
- Create `skills/flow-02-review/SKILL.md` in task 1.
- Create `skills/flow-03-dev/SKILL.md` in task 2.
- Create `skills/flow-04-dev-test/SKILL.md` in task 2.
- Create `skills/flow-05-prod/SKILL.md` in task 2.
- Create `skills/flow-06-prod-test/SKILL.md` in task 3.
- Create `skills/flow-07-done/SKILL.md` in task 3.
- Create `skills/flow-01-task/references/delivery-flow.md` for the shared gates. Resolve it from each stage through the installed skills directory.
- Create `hooks/flow-gate.py`. Modify `settings.json` for registration. Preserve managed home assembly.
- Modify `AGENTS.md`, `README.md` and the existing routing tests. Use `tests/test_delivery_flow.sh` for the new contract checks and `tests/test_flow_gate.py` for hook behavior.

## Execution order

Run tasks in order. Each task depends on the preceding deliverable. For each new test, confirm that its first failure identifies the missing behavior. Investigate unrelated failures separately.

### Task 1: Capture evidence and review the change

**Coverage:** R2–R6 / A2–A6. Preserve issue severity, isolated review and restart safety.

**Files:** Skills 01 and 02, shared delivery-flow.md, tests/test_delivery_flow.sh.

- [ ] **1.1** Create tests/test_delivery_flow.sh with strict Bash settings and a case selector. Run every implemented case when no argument is supplied. Add a review case that checks both frontmatter names, resolves both shared references and compares the four matrix rows with Critical/Critical/High, High/High/Medium, High/Medium/Low and Medium/Low/Low.
- [ ] **1.2** Run the focused check below. Expect missing stage 01.
- [ ] **1.3** Write the shared reference using R4 to R6. Keep the existing five ledger sections and one lifecycle. Save evidence and linked events before stage confirmation. Reconcile revision conflicts once and replay redacted spool entries without repeating external actions. Require explicit action approvals and retain verdicts with the parent. Separate the stage 01 consultant session from operators. Verify operator evidence. Continue independently if optional help fails. Preserve scope, revision, stable event keys, history rollover and client-specific slice IDs. Check the original business goal against observed evidence from stage 04 onward. In 01 capture measurable goals, alternatives, optional read-only advice, isolated implementation, verification and an open PR/MR after publication approval. In 02 inspect the exact revision, resolve blocking risks and recheck fixes without merging.
- [ ] **1.4** Repeat the check after the change. Expect exit 0, all 12 matrix cells matched, Review Ready withheld without an open review and DEV Ready withheld for a High issue in the walkthrough.

```bash
bash tests/test_delivery_flow.sh review
bash tests/test_task_ledger.sh
```

- [ ] **1.5** Review the diff and commit locally as `feat(flow): add task and review skills with shared evidence rules`.

### Task 2: Separate DEV delivery, acceptance and PROD release

**Coverage:** R3, R5, R6 / A3, A5, A6. Prevent unapproved or mismatched deployments.

**Files:** Skills 03, 04 and 05, tests/test_delivery_flow.sh.

- [ ] **2.1** Add a delivery case checking predecessor, allowed results and explicit authorization wording for each stage. Include all four stage 05 outcomes.
- [ ] **2.2** Run the focused check below. Expect missing stage 03.
- [ ] **2.3** Use DEV Ready for 03. Require approved merge and deployment plus running identity and smoke evidence. In 04 require DEV Deployed, live review, user journeys, regression checks and a PROD runbook. In 05 require PROD Ready, separate approval, artifact equivalence, release tag and stability window. Apply R3 precedence for rollback, known failure, insufficient evidence and success. Keep attempts distinct. Record the business result from 04 onward.
- [ ] **2.4** Repeat the check after the change. Expect exit 0 and all three gate contracts present. Walk through missing permission, changed build, failed startup, insufficient observations and completed rollback with no live actions.

```bash
bash tests/test_delivery_flow.sh delivery
```

- [ ] **2.5** Review the diff and commit locally as `feat(flow): add DEV and PROD delivery gates`.

### Task 3: Audit effects and close the correct scope

**Coverage:** R3–R7 / A3–A7. Prevent false claims of production success.

**Files:** Skills 06 and 07, tests/test_delivery_flow.sh.

- [ ] **3.1** Add a closure case checking separate audit and effect results, mandatory goals, both DEV-only paths and final ledger reconciliation.
- [ ] **3.2** Run the focused check below. Expect missing stage 06.
- [ ] **3.3** Require PROD: Success before 06. Separate Passed, Failed and Not Verified from Achieved, Partially Achieved, Not Achieved and Not Verified. Compare mandatory and optional goals separately. In 07 enforce R7. Require explicit permission to omit 04 after DEV Deployed. Permit DEV-only closure after PROD Ready without a PROD claim. Preserve graph, cleanup, wiki, issue tracker and lint requirements. Keep failed synchronization open.
- [ ] **3.4** Repeat the check after the change. Expect exit 0 and both DEV-only paths plus the PROD path documented. Reject missing skip approval, an unverified mandatory effect and failed synchronization in the walkthrough.

```bash
bash tests/test_delivery_flow.sh closure
```

- [ ] **3.5** Review the diff and commit locally as `feat(flow): add effect audit and scope-aware closure`.

### Task 4: Guard observable stage requests

**Coverage:** R1, R2, R6 / A1, A2, A6. Keep quoted commands and unrelated sessions from authorizing transitions.

**Files:** hooks/flow-gate.py, settings.json, tests/test_flow_gate.py, tests/test_delivery_flow.sh, tests/test_settings_managed_region.sh.

- [ ] **4.1** Add a hooks case to the Bash test and assert both registrations in the managed wiring test. Use unittest and subprocess.run with JSON stdin and a temporary CLAUDE_CONFIG_DIR. Send UserPromptSubmit with session_id, cwd and prompt "/flow-02-review". Follow with PreToolUse for Skill and tool_input.skill equal to flow-03-dev. Assert refusal with exit 2. Treat this Skill event as a synthetic capability test. Expect exit 0 for a matching invocation, an unrelated file read or a different session. Check that quoted examples, ordinary replies and changed projects clear or isolate prior requests. Compare available topic identifiers and defer absent ones to the parent.
- [ ] **4.2** Run the focused check below. Expect the missing hook to prevent a matching invocation from passing.
- [ ] **4.3** Register one command per event in settings.json using the existing $CLAUDE_CONFIG_DIR hook convention. Match explicit native commands at prompt start with an exact skill token. Clear stale request context on replacement. Retain only session, project, available topic and stage data in private transient state. Reject conflicting identifiable skill invocations. Return 0 for unrelated events and leave missing evidence to the parent. Never parse generic shell text as proof. Verify lib/config/isolated.sh preserves both entries when syncing managed settings. Run the Python cases through the hooks case.
- [ ] **4.4** Repeat the check after the change. Expect exit 0 from all checks. Verify exactly one registration per event after two setups, no stored prompt text and no cross-session refusal.

```bash
bash tests/test_delivery_flow.sh hooks
bash tests/test_settings_managed_region.sh
```

- [ ] **4.5** Review the diff and commit locally as `feat(flow): guard explicit stage requests in managed homes`.

### Task 5: Select the default workflow

**Coverage:** R1, R2 / A1. Prevent accidental rerouting of existing work.

**Files:** AGENTS.md, tests/test_task_modes.sh, tests/test_delivery_flow.sh.

- [ ] **5.1** Replace the direct-default assertion in the routing case. Add a routing case to the existing delivery test. Check the selection order and preserve existing explicit loop and chain assertions.
- [ ] **5.2** Run the focused check below. Expect the old direct default to fail the new assertion.
- [ ] **5.3** Use the exact instruction `Use Flow by default for new development tasks.` Resolve conversational requests, existing topics, conflicting requests and explicit alternatives before applying it. Preserve the CLAUDE.md link, chain approvals and active loop checks. Route a new default task to /flow-01-task. Require clarification on missing legacy state. Keep ordinary replies within the active stage. After a confirmed result, wait for an explicit next stage. Never replay a completed operation. Update route definitions and selection guidance together.
- [ ] **5.4** Repeat the check after the change. Expect both commands to exit 0 and no unconditional direct default in the startup template.

```bash
bash tests/test_task_modes.sh routing
bash tests/test_delivery_flow.sh routing
```

- [ ] **5.5** Review the diff and commit locally as `feat(flow): select Flow for new development tasks`.

### Task 6: Verify delivered skills and document usage

**Coverage:** R1–R7 / A1–A7. Distinguish discoverable skills from files present only in the template.

**Files:** tests/test_task_modes.sh, tests/test_delivery_flow.sh, README.md.

- [ ] **6.1** Extend the integration fixture to enumerate all seven skill names in the generated home and resolve each reference. Use a separate collision fixture. Verify that setup preserves its user-owned file and reports the conflict. Check README examples for /flow-01-task and /flow-07-done. Run all cases when test_delivery_flow.sh receives no argument.
- [ ] **6.2** Run the focused check below. Expect the missing README examples to fail.
- [ ] **6.3** Document native invocation, resume, explicit alternatives, manual transitions and approval boundaries. Use the existing isolated skill links and managed settings sync. Check that a user-owned collision survives. Compare discovery against the installed client's skill inventory in an isolated session. Record a blocked native check if the binary or access is unavailable.
- [ ] **6.4** Repeat the check after the change. Expect exit 0 and exactly seven distinct Flow entries, one shared reference and no extra invocable helper. Capture the seven names from the client skill picker separately. Record whether native invocation yields an identifiable hook event. If absent, exercise parent checks and report the limit. A synthetic Skill event cannot prove native dispatch.

```bash
bash -n tests/test_delivery_flow.sh
bash tests/test_delivery_flow.sh
bash tests/test_task_modes.sh integration
bash tests/test_task_modes.sh routing
bash tests/test_task_modes.sh loop
```

- [ ] **6.5** Review the diff and commit locally as `docs(flow): explain native usage and verify installed skills`.

### Task 7: Reconcile evidence across clients

**Coverage:** R1–R7 / A1–A7. Verify behavioral parity without treating text checks as runtime proof.

**Files:** Review the preceding task files. Keep results in the task ledger and the result review block of this plan.

- [ ] **7.1** Compare the seven name and gate contracts against the approved design. Use the same synthetic inputs in both clients. For each case record the request, precondition, observed verdict, evidence and prohibited side effects.
- [ ] **7.2** Wait for both clients to finish task 6 before comparing them. Walk through the following cases with simulated services in disposable worktrees. Require explicit evidence for each decision. Keep unobserved client behavior unverified.

| Input | Expected result |
|---|---|
| New task, explicit alternative, legacy resume, question | Start 01, respect selection, retain prior route, start no workflow respectively |
| 01 with and without publication approval | Only the reviewed and published fixture can reach Review Ready |
| 02 with a High issue or incomplete Medium deferral | Withhold DEV Ready until corrected |
| 03 with wrong build or failed smoke | Withhold DEV Deployed |
| 04 with missing runbook | Withhold PROD Ready |
| 05 with matching release, completed rollback, known failure or incomplete observations | Success, Rolled Back, Failed or Not Verified respectively |
| 05 without approval or with a changed artifact | Block deployment before any external action |
| 06 with missing measurements or a failed technical check | Distinguish Not Verified from Failed. Exercise all four effect statuses |
| 06 with passing audit and missing mandatory effect | Keep audit and effect separate. Block closure |
| 07 after 03 with or without skip permission, after 04 or after verified PROD | Accept only the authorized DEV-only and fully evidenced PROD paths |
| Partial write, repeated conflict, missing topic or stale request | Stop dependent work and retain evidence for reconciliation |
| Outage, duplicate event, revision conflict, restart after success | Keep history intact. Never repeat deployment or advance automatically |
| Missing operator, missing approval, unrelated prompt | Continue permitted local work only. Perform no unauthorized action |

- [ ] **7.3** For each stage pair a successful fixture with its failed case. Verify all failed entry checks preserve earlier evidence. Verify changed inputs invalidate dependent checks only. Compare the observed decisions with the other client during joint review. Require zero unauthorized actions, duplicate deliveries, lost events and unexplained verdict differences. Keep missing observations pending.
- [ ] **7.4** After focused checks pass, run the Bash regression suite once on the final stable fingerprint. Use tests/test_delivery_flow.sh as the suite entry for the Python hook cases. Inventory other repository test entry points and report their coverage separately. Reuse matching focused evidence outside this single suite pass. Expect exit 0. Keep any failing output and diagnose the smallest failing case.

```bash
for test_file in tests/test_*.sh; do bash "$test_file" || exit 1; done
```

- [ ] **7.5** Keep the approved plan body unchanged. Record the commit, relevant input hashes, commands, exit codes and limitations. Update current routing guidance and relevant iWiki pages. Verify the binding, applicable GWT scenarios, graph freshness and task-page lint. Preserve unresolved checks as pending. Run check-chain result against this plan and require OK before reporting completion.

**HUMAN CHECKPOINT.** Stop before any publication or live delivery. Keep approved external actions separate from the simulated acceptance checks.
