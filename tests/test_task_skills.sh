#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp"
cp -r .claude-isolated/skills "$tmp/"
export CLAUDE_CONFIG_DIR="$tmp"
skills="$CLAUDE_CONFIG_DIR/skills"
read_procedure() {
  local reference
  reference=$(sed -n 's|^Read `$CLAUDE_CONFIG_DIR/\(.*\)`\.$|\1|p' "$skills/$1/SKILL.md")
  test -n "$reference" && test -s "$CLAUDE_CONFIG_DIR/$reference"
}
payload="$skills/_shared/superpowers"
jq -e '.enabledPlugins["superpowers@claude-plugins-official"] == false' .claude-isolated/settings.json
test -s "$payload/LICENSE"
grep -qx '6.3.0' "$payload/VERSION"
test -z "$(find "$payload" -name SKILL.md)"
names=(systematic-debugging test-driven-development verification-before-completion requesting-code-review receiving-code-review
  brainstorming writing-plans executing-plans subagent-driven-development dispatching-parallel-agents)
test "$(find "$payload" -name procedure.md | wc -l)" -eq "${#names[@]}"
for name in "${names[@]}"; do
  entry="$skills/$name/SKILL.md"
  grep -qx "name: $name" "$entry"
  grep -Fq "_shared/superpowers/$name/procedure.md" "$entry"
  read_procedure "$name"
  test "$(grep -lFx "name: $name" "$skills"/*/SKILL.md | wc -l)" -eq 1
done
for name in using-superpowers using-git-worktrees finishing-a-development-branch writing-skills; do
  test ! -e "$skills/$name"
done
if grep -rE 'using-superpowers|using-git-worktrees|finishing-a-development-branch|superpowers:' "$payload"; then exit 1; fi
if grep -rF '$check-chain' "$payload"; then exit 1; fi
test -s "$payload/brainstorming/scripts/start-server.sh"
test -s "$payload/requesting-code-review/code-reviewer.md"
test -x "$payload/subagent-driven-development/scripts/sdd-workspace"
test -s "$payload/systematic-debugging/root-cause-tracing.md"
rm "$payload/brainstorming/procedure.md"
if read_procedure brainstorming; then exit 1; fi
for name in brainstorming writing-plans executing-plans subagent-driven-development dispatching-parallel-agents; do
  grep -q 'accepted chain/full' "$skills/$name/SKILL.md"
done
for name in subagent-driven-development dispatching-parallel-agents; do
  grep -q 'explicit user authorization in this session' "$skills/$name/SKILL.md"
done

# A local skill or payload must not silently shadow the managed procedure.
gate=.claude-isolated/hooks/chain-gate.py
invoke_debug() {
  printf '%s\n' '{"tool_name":"Skill","tool_input":{"skill":"systematic-debugging"}}' | python3 "$gate"
}
rc=0
invoke_debug || rc=$?
test "$rc" = 2
rm -r "$skills/systematic-debugging"
ln -s "$PWD/.claude-isolated/skills/systematic-debugging" "$skills/"
rc=0
invoke_debug || rc=$?
test "$rc" = 2
rm -r "$skills/_shared"
ln -s "$PWD/.claude-isolated/skills/_shared" "$skills/"
invoke_debug
