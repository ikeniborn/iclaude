---
name: flow-01-task
description: Start a new default development task (Lite/Full) or explicitly revisit Flow implementation.
---

# 01 Task

Read and apply the [shared gates](../flow-01-task/references/delivery-flow.md) before any work.

1. **Mandatory anti-duplication preflight (before designing or creating a branch/worktree):** check active sibling chats/sessions, run project-compliant `git fetch`, inspect `dev-*` branches, `git worktree list`, recent `origin/dev` commits, open PR/MRs, and reconcile with project backlog/wikis (**iWiki** active/recent `task` pages + project backlog/debt pages, permanent local backlog spool `backlog_spool.py --list --cwd .` synced when iWiki is reachable, **GitLab** Issues/MR/wiki or **GitHub** Issues/PR/wiki per repo). For legitimate `00 → 01` (`Research Ready`) or `05 → 01` (`Audit Failed`) transitions, ignore your own topic/branch but still check foreign parallel work. If a duplicate or parallel active work is found, **STOP**, report links and ask the user how to proceed; if a backlog/wiki item exists without active work, reuse its canonical `<topic>`/issue link.
2. Read project documentation, iWiki, code graph, GitLab/GitHub wiki (when used), existing solutions and all affected contract consumers. If the topic already completed `00-research` (`Research Ready`), inherit its confirmed facts, selected hypothesis and priority task packet from iWiki without redoing research from scratch unless scope changed. Reproduce the symptom when applicable.
3. Select mode (`Lite` or `Full`), scope (`PROD` or `DEV-only`) and whether deferred `05` audit is needed.
   Record plain Russian business intent without technical jargon ("что хотим получить": current problem, expected change, operational or product meaning for technical work), out-of-scope boundaries, mandatory versus optional goals, and (`Full` + `PROD`) baseline (metrics, load profile, data volume, configuration, window, sources; never substitute assumptions for facts).
4. For `PROD` scope, fetch remotes and run `git rev-list --left-right --count` plus `git diff --stat` between release and DEV branches for touched and imported files. Record `direct` vs `backport` and avoid `dev-only` dependencies missing on the release branch.
5. Compare substantive alternatives for compatibility, cost, risk and recovery, justifying the choice and rejected alternatives. Verify key hypotheses experimentally. In `Full` (or on explicit request), seek permitted independent read-only advice before deciding (advisory consultant, never an approval gate; skip in `Lite`, and skip when already verified in `00-research` with unchanged scope). Verify advice independently and resolve material ambiguities with the user.
6. Implement in the isolated topic worktree. Delegate well-specified deterministic code, unit or regression tests from an explicit case list and code-based pre-checks to an available operator tool (`minimal` profile) while keeping design, mock selection and review with the parent (never proxy trivial edits or iWiki updates). Verify the diff, tests and affected callers independently.
7. Batch-update the task page (`Lifecycle: in-progress`) and docs with the anti-duplication preflight summary, checks, fingerprints, residual risks, rejected alternatives and checks explicitly deferred to DEV/PROD; run `task-page lint`.
8. With explicit publication approval, push and open PR/MR against the agreed target.
9. Require passing local checks, current documentation and an open PR/MR for Review Ready; include the plain Russian business summary ("Для бизнеса: что хотим получить" and any design compromises) in the response.
   Otherwise preserve local work and report Review Not Ready.
