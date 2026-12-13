# Accepted chain procedure

Use this procedure only after the user accepts chain. Keep the current topic and task page.
Check the intent before requesting approval. Preserve the approved outcomes and constraints.

### Select the chain continuation

After intent validation, perform intent-scoped repository analysis and recommend
`execute` by default when implementation and verification are bounded. It implements
directly from the approved intent and marks Spec and Plan n/a. Recommend `full` only when
both an enumerated design-risk category and a named unresolved design decision are present:
a new module boundary, public compatibility strategy, architecture choice,
schema/migration/security/concurrency/transaction/data-integrity invariant, or coupled
subsystem design. Merely touching one of these areas is insufficient. General uncertainty,
task size, or the word "non-trivial" are not triggers.

Obtain acceptance before recording the continuation. Reopen the choice if new evidence changes the decision.
Never revise an approved artifact to fit a different route.

## Execute

Skip design and planning. Implement directly from the approved intent.
Use scoped debugging, testing, verification and review as needed.
Run `check-chain result` against the intent. Require OK before completion.

## Full

Require approval after each successful check. Fix failed checks at their source before continuing.

1. Load `brainstorming` with the approved intent. Use the Architectural path.
2. Check the written design with `check-chain spec`. Obtain approval before committing the design.
3. Load `writing-plans`. Check the plan with `check-chain plan`. Obtain approval before committing the plan.
4. Use `executing-plans` for inline work. Require explicit permission before delegation.
5. For authorized delegation, use `subagent-driven-development` or `dispatching-parallel-agents` within the approved scope.
6. Run `check-chain result` against the plan. Require OK before completion.

Use `git-workflow` for all Git operations. Keep publication approval separate.
Use the host's native skill invocation. Preserve transition checks and the exact topic's review hashes.
