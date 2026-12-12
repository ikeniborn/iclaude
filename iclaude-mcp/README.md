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
| `iclaude_run` | Supply `prompt`. Optionally set `cwd`, `model`, `router`, `sandbox`, `session_id`, `async_mode`, or `timeout_seconds`. |
| `iclaude_review` | Name the files in `prompt` or include a diff. The review is read-only. It accepts run options except sandbox and session ID. |
| `iclaude_sessions` | List successful sessions for `cwd` in this server process. Resume with the same directory and route. |
| `iclaude_list_models` | Return Claude aliases and configured CCR provider/model pairs. Availability depends on the provider. |
| `iclaude_status` | Check installed binaries, server defaults and active job count. This check makes no model request. |
| `iclaude_job_status` | Pass `job_id` for one result. Omit it for recent IDs and states. |
| `iclaude_job_wait` | Wait for `job_id` with an optional `timeout_seconds`. |
| `iclaude_job_cancel` | Stop the process group for `job_id`. Cancellation cannot reverse file edits. |

Example arguments for a routed run follow.

```json
{"prompt":"Summarize README.md","cwd":"/absolute/path/to/project","router":true,"async_mode":true}
```

Set `router` to false for direct Claude. Omit it to inherit the launch flag.
The worker passes a true selection through the existing iclaude CLI flag. Missing CCR causes a tool error.
The default wait is 120 seconds. Set a positive wait up to 3600 seconds.
A timeout returns a running job ID. Use job_wait again to retrieve the result.
Successful requests return `final_text`, `session_id`, `router`, `status` and `job_id`.
The server retains up to 32 jobs and runs four workers concurrently. Restarting clears the registry.

## Architecture and access

The entrypoint starts Python before normal CLI bootstrap. Only JSON-RPC goes to MCP stdout.
The stdio, HTTP and loopback checks adapt the sibling icodex-mcp implementation at icodex revision 04f07da.
Each job launches a separate iclaude process with the prompt on stdin. The server extracts the Claude JSON result and discards launcher logs.
Workers use per-project homes under `.claude-homes/_mcp/`. They use the existing authentication policy and proxy configuration.
The worker suppresses wrapper-added search and iwiki servers, Chrome and permission bypass.
It uses restricted mode, strict MCP configuration and a tool allowlist.
Read-only calls offer Read, Grep and Glob. Explicit `sandbox: "workspace-write"` adds Edit and Write.
The policy operates through Claude tools. The wrapper does not create an operating-system sandbox.
Use trusted workspaces. File contents, prompts and model responses can contain sensitive data.

## Register clients

Back up existing client files. If a server name already exists, compare its command before editing.
Use an absolute executable path that will remain available after branch cleanup.

For global Antigravity registration, use its CLI.

```bash
agy mcp add iclaude -- "$HOME/.local/bin/iclaude" --mcp-server --router --allowed-root "$HOME/Documents/Project"
agy mcp list
```

For icodex, append this table outside managed regions in each selected project home configuration and in the template for future homes.
Replace both sample paths. The template is `.codex-isolated/config.toml`. Existing homes use `.codex-homes/<project>-<hash>/config.toml`.

```toml
[mcp_servers.iclaude]
command = "/absolute/path/to/iclaude"
args = ["--mcp-server", "--router", "--allowed-root", "/absolute/project/root"]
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
6. If a job is still running, wait or cancel it by ID.
7. For rollback, stop the clients. Remove only the new server entries. Restore a backup only if no later edits would be lost.
8. Restart the clients. Verify their prior server lists.

Run the deterministic checks from the branch root.

```bash
python3 -m pytest -q tests/test_iclaude_mcp.py
bash tests/test_router_mcp_launch.sh
```
