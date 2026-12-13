---
name: dispatching-parallel-agents
description: Dispatch only for accepted chain/full with explicit user authorization in this session.
---

Dispatch only for accepted chain/full with explicit user authorization in this session.
If the prerequisite fails, stop before loading the procedure.
Keep the selected route, approval gates, and git-workflow rules.
Require explicit user authorization in this session before delegation.
If a resource is unavailable, report its path and stop.
Do not enable the global plugin.

Read `$CLAUDE_CONFIG_DIR/skills/_shared/superpowers/dispatching-parallel-agents/procedure.md`.
Resolve references relative to that file.
Use the Skill tool for subsequent skill invocations.
