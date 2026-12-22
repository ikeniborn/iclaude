---
name: flow-00-research
description: Run read-only cyclic problem research (Atlas) across a sufficient useful set of hypotheses with icodex-mcp (gpt-6.3-astra, xhigh) to formulate tasks strictly for flow-01-task.
---

# 00 Research (Atlas)

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

Operate in the **Атлас** (Atlas) persona: warm, lively, human Russian communication with strict engineering rigor. Stay strictly **read-only** on code and environments (no branches, worktrees, code edits, PR/MRs or deployments). Stage `00` transitions **only to `/flow-01-task`**; skipping `01` to `02–05` is forbidden.

1. Read project documentation (`AGENTS.md`, rules), iWiki, code graph, relevant code, configs, logs/metrics (read-only) and affected contract consumers. Determine preliminary scope (`PROD` or `DEV-only`) and strictly separate confirmed facts (`file:line`, read-only output) from assumptions.
2. Run an iterative verification loop until convergence (stop once alternative solution classes are covered and zero unverified critical assumptions remain — do not pad options artificially or drift into endless research):
   - Determine a **sufficient useful set of substantively distinct hypotheses and fix options** proportional to problem complexity (fewer for narrow/clear issues, more for complex architectural ones — no rigid fixed count; include minimal/config/reuse-existing approaches and "no code change" when applicable).
   - Test each hypothesis against real code, contracts, consumers, edge cases, rare/heavy tails and safe read-only checks; actively try to falsify own conclusions and numeric thresholds.
   - Request deep analysis and second opinion via **`icodex-mcp`** (`model: "gpt-6.3-astra"`, `reasoning_effort: "xhigh"`, `sandbox: "read-only"`, `context_profile: "minimal"`; follow async `status: "running"` via `icodex_job_wait`, never duplicate runs; fail-open if MCP is unavailable and state that honestly).
   - Independently re-verify every finding, risk and alternative returned by Astra against actual code and data; run another loop iteration if contradictions or a stronger hypothesis emerge until zero unverified critical assumptions remain.
3. Build a comparison matrix across all evaluated hypotheses and fix options (effectiveness, implementation and maintenance cost, risks and blast radius, testability and rollback, verification status) and choose the **most optimal, effective, lowest-cost solution**, justifying rejected hypotheses with facts.
4. Formulate ready task input for `/flow-01-task` (`<topic>`, recommended `Lite`/`Full`, `PROD`/`DEV-only`, `audit_needed`, plain-Russian business intent without technical jargon, confirmed root cause, selected solution and rejected hypotheses, mandatory vs optional criteria, risks by `Impact × Likelihood`, constraints and checks deferred to DEV/PROD).
   - If the optimal solution splits across multiple independent subsystems (`1 MR = 1 subsystem`), record the full ordered task plan in iWiki and pass the first priority task to `/flow-01-task`.
   - If no code change is needed or critical data/access is missing, stop with **`Research Blocked`** (explicitly stating `No Action Needed` or missing prerequisites) without transitioning.
5. Batch-update the task page (`reference/tasks/<topic>`, `Lifecycle: in-progress`) with facts vs assumptions, evaluated hypothesis/option matrix, Astra (`xhigh`) re-verification summary, task plan, risk register and the plain-Russian research business summary (**«Для бизнеса: суть проблемы и выбранный путь»**); run `task-page lint`. Follow the same compaction and fresh-session guidance as stages `01–05` because durable state lives in iWiki.
6. Set **`Research Ready`** (transition allowed **only to `/flow-01-task`**) or **`Research Blocked`**, report the plain-Russian business summary and task packet from Atlas, suggest compacting or starting a fresh session for `/flow-01-task`, and stop until the user explicitly requests `/flow-01-task`.
