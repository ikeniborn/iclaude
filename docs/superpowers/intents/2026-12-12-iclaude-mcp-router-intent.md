---
review:
  intent_hash: "062efeb5a1dcbccb"
  last_run: 2026-12-12
  phases:
    structure: {status: passed}
    completeness: {status: passed}
    clarity: {status: passed}
    consistency: {status: passed}
    alignment: {status: passed}
  findings: []
result_check:
  verdict: OK
  source: intent
  intent_hash: "062efeb5a1dcbccb"
  last_run: 2026-12-12
  reviewed: true
  docs_checked: true
workflow:
  route: chain
  continuation: execute
---
# Intent: iclaude-mcp-router

**Date:** 2026-12-12
**Status:** approved

## Objective
Give local MCP clients access to isolated Claude Code through iclaude, using CCR for the current deployment. The user deferred direct login and direct live verification.

## Desired Outcomes
- Clients can initialize over stdio and authenticated loopback Streamable HTTP and list the same tools.
- Users can run prompts, review code, list models and sessions, resume a session and inspect status.
- Clients can discover supported reasoning effort levels for each model and route. Preserve the existing model lists.
- Users can request reasoning_effort on runs and reviews. Reject unverified combinations before starting a job.
- Forward a supported level to Claude Code. Preserve existing behavior when the request omits the level.
- Users can start background jobs, check them, wait for results and cancel them.
- Installed clients use CCR without a per-call override. The CLI accepts --router with --mcp-server. Keep per-call route selection available.
- Antigravity globally and all existing and new icodex project homes can discover iclaude. The iclaude project can discover icodex-mcp.
- Operators can reproduce setup, verification and recovery from the runbook.

## Health Metrics
- Emit zero non-protocol stdout lines on stdio and zero secret values in diagnostics.
- Preserve existing client settings and pass ordinary CLI, CCR and iwiki regression checks.
- Accept zero silent effort downgrades in the supported model and route matrix. Verify native forwarding with a local endpoint.
- Allow zero recursive MCP launches and zero silent fallbacks from requested CCR to direct Claude.

## Strategic Context
- Interacts with: iclaude, Claude Code, CCR, Antigravity, icodex and its project homes.
- Priority trade-off: prefer isolation and configuration integrity over startup speed.

## Constraints
### Steering
- Follow the icodex MCP runbook and adapt the tools to Claude Code.
- Use only small CCR live probes without project data for current acceptance.
### Hard
- Default the installed clients to CCR and read-only access. Require explicit workspace writes. Exclude shell tools.
- Restrict configured working directories to projects under ~/Documents/Project.
- Back up client configuration before changes. Preserve unrelated entries.
- Keep secrets out of the repository. Do not publish changes or replace credentials.

## Autonomy Zones
- Full autonomy (reversible, low risk): local code, tests, documentation and isolated verification.
- Guarded (log + confidence threshold): install the local launch command and update the named clients only after backup and conflict checks.
- Proposal-first (needs approval): widen access or change existing conflicting settings.
- No autonomy (human only): credential replacement and publication.

## Stop Rules
- Halt if: configuration conflicts or backup failure prevent a safe update.
- Escalate if: CCR needs new credentials or broader permissions.
- Done when: both transports expose the tools, the registered client command returns a model result through CCR, job controls work and all named clients resolve their registrations.
