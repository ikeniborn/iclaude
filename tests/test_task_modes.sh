#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp"
H=.claude-isolated
print_info() { :; }
print_warning() { echo "$*" >&2; }
source lib/config/env-map.sh
source lib/config/isolated.sh
mkdir -p "$tmp/home"
seed_home_settings "$tmp/home" "$H"
capture() {
  sync_home_settings "$tmp/home" "$H"
  jq -S '.enabledPlugins, (.hooks[][]?.hooks[]?.command)' "$tmp/home/settings.json"
  ls -1 "$H/skills"
}
case ${1:-baseline} in
  baseline)
    test -s "$H/AGENTS.md"
    wc -c "$H/AGENTS.md"
    capture > "$tmp/first"
    capture > "$tmp/second"
    diff -u "$tmp/first" "$tmp/second"
    cat "$tmp/first"
    ;;
  integration)
    export LIB_DIR="$PWD/lib"
    source "$LIB_DIR/launcher/launch.sh"
    mkdir "$tmp/project"
    cat > "$tmp/record" <<'REC'
#!/usr/bin/env bash
set -eu
home="${CLAUDE_CONFIG_DIR:-${CODEX_HOME:-}}"
test -f "$home/hooks/loen-dispatch.py"
for name in loop-start brainstorming systematic-debugging; do
  test -s "$home/skills/$name/SKILL.md"
done
for name in using-superpowers using-git-worktrees finishing-a-development-branch; do
  test ! -e "$home/skills/$name"
done
test -f "$home/hooks/flow-gate.py"
entries=("$home"/skills/flow-*/SKILL.md)
test "${#entries[@]}" -eq 7
for name in flow-01-task flow-02-review flow-03-dev flow-04-dev-test flow-05-prod flow-06-prod-test flow-07-done; do
  dir="$home/skills/$name"
  grep -Fxq "name: $name" "$dir/SKILL.md"
  ref=$(sed -n 's/.*shared gates](\([^)]*\)).*/\1/p' "$dir/SKILL.md")
  test "$dir/$ref" -ef "$home/skills/flow-01-task/references/delivery-flow.md"
done
echo "verified native handoff"
REC
    chmod +x "$tmp/record"
    export CLAUDE_CONFIG_DIR="$tmp/home" ISOLATED_CONFIG_DIR="$PWD/$H"
    export ANTHROPIC_API_KEY=fixture USE_ROUTER_FLAG=false USE_PII_PROXY_FLAG=false
    export ISOLATED_NVM_DIR="$tmp/nvm" ICLAUDE_MCP_DEPTH=1
    detect_nvm() { return 0; }
    get_nvm_claude_path() { printf '%s' "$tmp/record"; }
    get_cli_version() { echo unknown; }
    for pass in 1 2; do
      link_shared_assets "$CLAUDE_CONFIG_DIR" "$ISOLATED_CONFIG_DIR"
      capture > "$tmp/$pass"
      jq -e '.enabledPlugins["loen@iclaude"] == false and .enabledPlugins["superpowers@claude-plugins-official"] == false' "$CLAUDE_CONFIG_DIR/settings.json" >/dev/null
      (cd "$tmp/project"; launch_claude false --print fixture) | grep -Fx 'verified native handoff'
    done
    diff -u "$tmp/1" "$tmp/2"
    private="$tmp/collision/skills/flow-01-task"
    mkdir -p "$private"
    echo original > "$private/SKILL.md"
    link_shared_assets "$tmp/collision" "$ISOLATED_CONFIG_DIR" 2>"$tmp/errors"
    grep -Fxq "Preserved conflicting skill: $private" "$tmp/errors"
    grep -Fxq original "$private/SKILL.md"
    ;;
  routing)
    rules="$H/AGENTS.md"
    fix="$H/skills/fix-intent"
    ref="$fix/references/task-modes.md"
    grep -Fq 'Use Flow by default for new development tasks.' "$rules"
    grep -Fq 'Do not start a loop without an explicit request' "$rules"
    grep -Fq 'Do not advance a stage automatically' "$rules"
    grep -Fq 'Reuse the existing task page' "$rules"
    grep -Fq 'Reuse the verified worktree only while its PR/MR remains unmerged.' "$rules"
    grep -Fq 'Resume delivery from the ledger and verified artifact identity.' "$rules"
    if grep -Eq 'superpowers:|using-superpowers|finishing-a-development-branch' "$rules"; then exit 1; fi
    grep -Fq 'references/task-modes.md' "$fix/SKILL.md"
    if grep -F 'superpowers:' "$fix/SKILL.md" "$H/skills/check-chain/SKILL.md"; then exit 1; fi
    grep -Fq 'Recheck the approved body' "$fix/SKILL.md"
    grep -Fq 'Skip design and planning' "$ref"
    grep -Fq 'Require approval after each successful check' "$ref"
    grep -Fq 'check-chain result' "$ref"
    test "$(readlink "$H/CLAUDE.md")" = AGENTS.md
    ;;
  finish|skills|loop) bash "tests/test_task_$1.sh" ;;
  *) exit 2 ;;
esac
