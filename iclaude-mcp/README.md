# iclaude MCP server and operator runbook

Use the local server to call isolated Claude Code from Antigravity, Codex or another MCP client.
The server uses Python 3.10+ and its standard library. The worker needs an installed iclaude runtime.
The verified Claude Code version is 2.1.283. It supports restricted mode and noninteractive permission handling.

## Start the server

Run these commands from the iclaude checkout. Select one server command per process.

```bash
./iclaude.sh --mcp-server --version
./iclaude.sh --mcp-server --help
./iclaude.sh --mcp-server --allowed-root "$HOME/Documents/Project"
```

For a routed default, use either flag order. Configure the [router](../docs/functions/ROUTER.md) first.

```bash
./iclaude.sh --router --mcp-server --allowed-root "$HOME/Documents/Project"
```

The server uses stdio by default. Without an explicit root it accepts the startup directory and its descendants.
Repeat `--allowed-root` to allow multiple trees. Pass an absolute `cwd` if the client starts outside the allowed tree.
Use `--max-sandbox read-only` to prohibit edits for every call.

### Timeouts, heartbeats, and debug logging

| Flag | Environment variable | Default | Purpose |
| --- | --- | --- | --- |
| `--default-timeout` | `ICLAUDE_MCP_DEFAULT_TIMEOUT` | `120` | Default sync/wait timeout in seconds before returning a running `job_id`. |
| `--max-wait-timeout` | `ICLAUDE_MCP_MAX_WAIT_TIMEOUT` | `150` | Server ceiling for per-call `timeout_seconds`. Higher values are soft-clamped with `timeout_clamped: true`. |
| `--heartbeat-interval` | `ICLAUDE_MCP_HEARTBEAT_INTERVAL` | `10` | Interval in seconds for per-waiter `notifications/progress` heartbeats (`0` disables). |
| — | `ICLAUDE_MCP_DEBUG_PROTOCOL` | unset | Set to `1` to emit redacted JSON-RPC metadata diagnostics to `stderr` only (`stdout` remains strict JSON-RPC). |

For Streamable HTTP, supply a private bearer token through the environment. Keep the token out of command arguments and logs.

```bash
export ICLAUDE_MCP_AUTH_TOKEN="$(openssl rand -hex 32)"
./iclaude.sh --mcp-server --router --transport http --host 127.0.0.1 --port 8766 --allowed-root "$HOME/Documents/Project"
```

Connect to `http://127.0.0.1:8766/mcp`. Send the same token as a Bearer credential.
The server accepts loopback hosts, checks Host and Origin, and limits HTTP bodies to 4 MiB.
GET /health returns process health without authentication. All clients with the token share one job and session registry.
Use separate server processes for different trust boundaries.

## Tools

| Name | Inputs and behavior |
| --- | --- |
| `iclaude_run` | Supply `prompt`. Optionally set `cwd`, `model`, `reasoning_effort`, `router`, `sandbox`, `session_id`, `async_mode`, or `timeout_seconds`. |
| `iclaude_review` | Name the files in `prompt` or include a diff. The review is read-only. It accepts run options except sandbox and session ID. |
| `iclaude_sessions` | List successful sessions for `cwd` in this server process. Resume with the same directory and route. |
| `iclaude_list_models` | Return `aliases`, `router_models` and per-route effort support in `models`. Availability depends on the provider. |
| `iclaude_status` | Check installed binaries, server defaults (`default_timeout_seconds`, `max_wait_timeout_seconds`, `heartbeat_interval_seconds`), and active job count. This check makes no model request. |
| `iclaude_job_status` | Pass `job_id` for one result and its activity telemetry. Omit it for recent IDs, states, and telemetry. |
| `iclaude_job_wait` | Wait for `job_id` with an optional `timeout_seconds` (soft-clamped to `--max-wait-timeout`). Emits per-waiter heartbeats when `_meta.progressToken` is supplied. |
| `iclaude_job_cancel` | Stop the process group for `job_id`. Cancellation cannot reverse file edits. |

Example arguments for a routed run follow.

```json
{"prompt":"Summarize README.md","cwd":"/absolute/path/to/project","router":true,"async_mode":true}
```

Set `router` to false for direct Claude. Omit it to inherit the launch flag.
The worker passes a true selection through the existing iclaude CLI flag. Missing CCR causes a tool error.
The default wait is 120 seconds (`--default-timeout`), soft-clamped to `--max-wait-timeout` (default 150 seconds) so calls promote cleanly to `status: "running"` before a 180-second MCP client RPC timeout.
A timeout returns a running job ID. Use `iclaude_job_wait` again to retrieve the result without launching a duplicate job.
Successful requests return `final_text`, `session_id`, `router`, `status` and `job_id`.
The server retains up to 32 jobs and runs four workers concurrently. Restarting clears the registry.

### Activity telemetry and notifications

Every snapshot from `iclaude_run`, `iclaude_review`, `iclaude_job_status`, and `iclaude_job_wait` includes additive activity telemetry alongside the existing keys:

- `phase`: `queued` (waiting for a worker slot), `starting`, `running`, `reviewing`, `completed`, `failed`, or `cancelled`.
- `elapsed_seconds`, `progress_count`, `last_activity_at`, `seconds_since_last_activity`, `last_progress_message`, `recent_activity` (ring buffer capped at 10 entries), `worker_alive`, `partial_text`.
- `effective_timeout_seconds` and `timeout_clamped` (indicating whether the server clamped the requested wait to `--max-wait-timeout`).

Terminal states (`completed`, `failed`, `cancelled`) are immutable: late activity updates never overwrite a finished `status` or `phase`.
When a caller supplies `_meta.progressToken`, each active waiter receives periodic `notifications/progress` heartbeats every `--heartbeat-interval` seconds on its own stream without broadcasting across other concurrent waiters and without resetting `last_activity_at`.
The server advertises `"logging": {}` in `initialize`, accepts `logging/setLevel` (rejecting unsupported levels with `-32602`), and emits throttled `info`-level `notifications/message` updates on phase transitions.
All progress notifications, log notifications, telemetry strings, and `ICLAUDE_MCP_DEBUG_PROTOCOL=1` stderr diagnostics pass through secret redaction.

## Choose reasoning effort

Call `iclaude_list_models` with an empty object. Each entry in `models` provides `model`, `router` and `supported_reasoning_efforts`.
Copy the model and route from the same entry. Choose one advertised level for `iclaude_run` or `iclaude_review`.
An empty list means the server cannot verify explicit effort control. Omit `reasoning_effort` to keep the usual behavior.

For a configured CCR provider named `messages` with Anthropic pass-through, a request can look like this.

```json
{"prompt":"Review the supplied diff.","router":true,"model":"messages,claude-sonnet-5","reasoning_effort":"high"}
```

For a native Claude session with an existing login, use a native model and select the direct route.

```json
{"prompt":"Explain the supplied function.","router":false,"model":"sonnet","reasoning_effort":"medium"}
```

- The catalog uses the tested [Claude Code effort levels](https://code.claude.com/docs/en/model-config#adjust-effort-level) for the pinned CLI. It does not check account access. Recheck the mapping after a CLI upgrade.
- The accepted names are `low`, `medium`, `high`, `xhigh` and `max`. Claude 4.6 excludes `xhigh`. The current `haiku` alias resolves to Haiku 4.5 and has no explicit levels.
- For native requests, specify a model when requesting effort. For new CCR calls, an omitted model selects the configured `Router.default` pair.
- On resume, the server can reuse a previously selected model from that session. If the model is unknown, specify it. Effort applies to one call.
- CCR 2.0 must preserve Anthropic's `output_config.effort`. Use a listed Claude ID and only the `Anthropic` transformer at provider level. Omit model transformers or use only `Anthropic`.
- The current Framework Qwen route strips reasoning controls. Omit the field for this route. Backend reasoning can still run independently.
- Invalid or unsupported combinations return a tool error before a job starts. For supported calls, the worker passes `--effort` and clears inherited `MAX_THINKING_TOKENS` and `CLAUDE_CODE_EFFORT_LEVEL` in its process. Provider policies can still limit effort.

## Architecture and access

The entrypoint starts Python before normal CLI bootstrap. Only JSON-RPC goes to MCP stdout.
The stdio, HTTP, protocol telemetry, and loopback checks follow the hardened sibling `icodex-mcp` design.
Each job launches a separate iclaude process with the prompt on stdin. The server reads child output incrementally to update `last_activity_at` and `worker_alive`, extracts the Claude JSON result, and discards launcher logs.
On cancellation (`iclaude_job_cancel` or MCP `notifications/cancelled`), the worker sends `SIGTERM` to the child process group and escalates to `SIGKILL` only if the process has not exited after a brief grace window.
On stdio, `BrokenPipeError` or closed stdout cancels active request handlers immediately (including during post-EOF task drain), while a clean stdin EOF with stdout still open drains in-flight requests normally.
On Streamable HTTP SSE, a client disconnect detaches the SSE handler promptly without cancelling background jobs; clients can reconnect and inspect or await the same `job_id`.
Workers use per-project homes under `.claude-homes/_mcp/`. They use the existing authentication policy and proxy configuration.
The worker suppresses wrapper-added search and iwiki servers, Chrome and permission bypass.
It uses restricted mode, strict MCP configuration and a tool allowlist.
Read-only calls offer Read, Grep and Glob. Explicit `sandbox: "workspace-write"` adds Edit and Write.
The policy operates through Claude tools. The wrapper does not create an operating-system sandbox.
Use trusted workspaces. File contents, prompts and model responses can contain sensitive data.

## Register clients

Back up existing client files. If a server name already exists, compare its command before editing.
Use an absolute executable path that will remain available after branch cleanup.

For global Antigravity registration, align server timeouts below Antigravity's 180-second RPC timeout (`--default-timeout 60`, `ICLAUDE_MCP_MAX_WAIT_TIMEOUT=150`, `ICLAUDE_MCP_HEARTBEAT_INTERVAL=10`, and `timeoutSeconds: 180`).

```bash
agy mcp add iclaude -- "$HOME/.local/bin/iclaude" --mcp-server --router --default-timeout 60 --max-wait-timeout 150 --heartbeat-interval 10 --allowed-root "$HOME/Documents/Project"
agy mcp list
```

Equivalent `~/.gemini/antigravity/mcp_config.json` entry:

```json
{
  "mcpServers": {
    "iclaude": {
      "command": "/absolute/path/to/iclaude",
      "args": [
        "--mcp-server",
        "--router",
        "--default-timeout", "60",
        "--allowed-root", "/absolute/project/root"
      ],
      "env": {
        "ICLAUDE_MCP_MAX_WAIT_TIMEOUT": "150",
        "ICLAUDE_MCP_HEARTBEAT_INTERVAL": "10"
      },
      "timeoutSeconds": 180
    }
  }
}
```

For icodex, append this table outside managed regions in each selected project home configuration and in the template for future homes.
Replace both sample paths. The template is `.codex-isolated/config.toml`. Existing homes use `.codex-homes/<project>-<hash>/config.toml`.

```toml
[mcp_servers.iclaude]
command = "/absolute/path/to/iclaude"
args = ["--mcp-server", "--router", "--default-timeout", "60", "--max-wait-timeout", "150", "--allowed-root", "/absolute/project/root"]
tool_timeout_sec = 180
```

To use this branch before merge, install a private copy under a distinct local name.
The following example assumes a new destination and an installed checkout at the path in `runtime`.
Run it from the branch root. Keep the private copy in sync when the launcher changes.

```bash
runtime="$HOME/Documents/Project/iclaude"
dest="$HOME/.local/share/iclaude-mcp"
mkdir -m 700 "$dest"
cp -R iclaude.sh VERSION lib iclaude-mcp "$dest/"
ln -s "$runtime/.nvm-isolated" "$runtime/.claude-isolated" "$runtime/.claude_config" "$runtime/.nvm-isolated-lockfile.json" "$dest/"
ln -s "$dest/iclaude.sh" "$HOME/.local/bin/iclaude-mcp"
```

Use the new executable path in place of iclaude in the client examples.
For reverse access, run Claude Code from the iclaude project with its interactive project home selected.
Use local scope to keep icodex private to this project. Replace the home path before use.

```bash
export CLAUDE_CONFIG_DIR="/absolute/path/to/iclaude/.claude-homes/<project>-<hash>"
.nvm-isolated/npm-global/bin/claude mcp add --scope local icodex -- "$HOME/.local/bin/icodex" --mcp-server --allowed-root "$PWD"
.nvm-isolated/npm-global/bin/claude mcp get icodex
```

## Delegate from an interactive Claude session

The [icodex-agent skill](../.claude-isolated/skills/icodex-agent/SKILL.md) and its [activation rule](../.claude-isolated/CLAUDE.md) live in the shared isolated store.
Each isolated home links to these assets. Keep the icodex MCP registration scoped to the authorized project.

1. From the iclaude project, start the interactive launcher with `--router`.
2. Check that the icodex MCP server is connected. Confirm that `/icodex-agent` appears once.
3. Enter `/icodex-agent` followed by the task, permitted scope and expected result.
4. For a smoke test, ask Codex to compute a sum in read-only mode without accessing files.
5. Check the actual `icodex_run` result and compare it with Claude's answer. If the job is running, wait on its original ID.

Authorized tasks can include implementation, test execution and documentation. Request write access explicitly for edits.
Claude also uses a separate read-only assessment for task results, plans, tests and audits.
The restricted iclaude MCP workers disable nested MCP calls.

## Verification and recovery

1. Restart the client. Check that tools/list returns eight iclaude tools.
2. Call iclaude_status. Check the executable and routing flags.
3. In an empty allowed directory, ask iclaude_run to reply with MCP_OK. For a routed deployment, omit the per-call router option and confirm that the result reports `router: true`.
4. Skip direct login for a CCR deployment. If you later enable direct subscription calls, complete interactive iclaude onboarding first.
5. If CCR fails, check router.json, provider availability and CCR installation. Keep credentials outside tracked files.
6. If a job is still running, inspect `phase`, `seconds_since_last_activity`, `recent_activity`, and `worker_alive` with `iclaude_job_status` before assuming a stall, then continue with `iclaude_job_wait` or stop it with `iclaude_job_cancel`.
7. Set `ICLAUDE_MCP_DEBUG_PROTOCOL=1` in the server environment when diagnosing client protocol or timeout issues; redacted metadata logs go to `stderr` only.
8. For rollback, stop the clients. Remove only the new server entries. Restore a backup only if no later edits would be lost.
9. Restart the clients. Verify their prior server lists.

Run the deterministic checks from the branch root.

```bash
python3 -m pytest -q tests/test_iclaude_mcp.py
bash tests/test_router_mcp_launch.sh
```
