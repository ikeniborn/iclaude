#!/usr/bin/env bash
# Unit tests for the shared-asset symlink layer (lib/config/isolated.sh, S2 slice):
# link_shared_assets + its wiring into setup_claude_home.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

WARNINGS=""
print_info()    { :; }
print_warning() { WARNINGS+="$*"$'\n'; }
print_error()   { :; }

source "$ROOT/lib/config/env-map.sh"
source "$ROOT/lib/config/isolated.sh"

PASS=0; FAIL=0
assert_eq() { if [[ "$1" == "$2" ]]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); echo "FAIL [$3]: got '$1' expected '$2'"; fi; }
assert_true() { if eval "$1"; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); echo "FAIL [$2]"; fi; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Fake store with a subset of managed entries (commands/, agents/ deliberately absent).
STORE="$TMP/store"
mkdir -p "$STORE/skills/demo" "$STORE/hooks" "$STORE/mcp" "$STORE/plugins" "$STORE/scripts"
echo "guidance" > "$STORE/CLAUDE.md"
echo '{}' > "$STORE/.credentials.json"
echo '{}' > "$STORE/router.json"

HOME_DIR="$TMP/home"
mkdir -p "$HOME_DIR"

# CCR plugins are shared assets; CCR PID/config state remains home-local.
mkdir -p "$STORE/.claude-code-router/plugins"
echo 'module.exports = class {};' > "$STORE/.claude-code-router/plugins/probe.js"

# --- fresh home: links created for every existing store entry ---
link_shared_assets "$HOME_DIR" "$STORE"; rc=$?
assert_eq "$rc" "0" "link: exit 0 on fresh home"
for e in skills hooks mcp plugins scripts CLAUDE.md router.json; do
  assert_true '[[ -L "$HOME_DIR/'"$e"'" && "$(readlink "$HOME_DIR/'"$e"'")" == "$STORE/'"$e"'" ]]' "link: $e linked to store"
done
assert_true '[[ ! -e "$HOME_DIR/.credentials.json" && ! -L "$HOME_DIR/.credentials.json" ]]' "auth: fresh credentials not linked by asset repair"
printf '%s\n' '{"claudeAiOauth":{"accessToken":"fixture-independent"}}' > "$HOME_DIR/.credentials.json"
credential_before="$(sha256sum "$HOME_DIR/.credentials.json")"
link_shared_assets "$HOME_DIR" "$STORE"
assert_eq "$(sha256sum "$HOME_DIR/.credentials.json")" "$credential_before" "auth: independent credentials preserved"

assert_true '[[ -L "$HOME_DIR/.claude-code-router/plugins" ]]' "CCR plugins linked on fresh home"
assert_true '[[ -f "$HOME_DIR/.claude-code-router/plugins/probe.js" ]]' "CCR plugin resolves from project home"
assert_true '[[ ! -L "$HOME_DIR/.claude-code-router" ]]' "CCR state directory remains home-local"

# --- absent store entries are skipped without error, no dangling link ---
assert_true '[[ ! -e "$HOME_DIR/commands" && ! -L "$HOME_DIR/commands" ]]' "link: absent commands skipped"
assert_true '[[ ! -e "$HOME_DIR/agents" && ! -L "$HOME_DIR/agents" ]]' "link: absent agents skipped"

# --- updated shipped guidance reaches an existing home through its shared link ---
assert_true 'test "$ROOT/.claude-isolated/CLAUDE.md" -ef "$ROOT/.claude-isolated/AGENTS.md"' "guidance: launcher uses AGENTS.md"
cp "$ROOT/.claude-isolated/CLAUDE.md" "$STORE/CLAUDE.md"
assert_true 'cmp -s "$ROOT/.claude-isolated/CLAUDE.md" "$HOME_DIR/CLAUDE.md"' "guidance: shipped policy update reaches existing home"

# --- correct link untouched, idempotent second run ---
link_shared_assets "$HOME_DIR" "$STORE"
assert_eq "$(readlink "$HOME_DIR/skills")" "$STORE/skills" "link: idempotent rerun keeps target"

# --- wrong-target link repaired ---
rm "$HOME_DIR/hooks"; ln -s "$TMP/elsewhere" "$HOME_DIR/hooks"
link_shared_assets "$HOME_DIR" "$STORE"
assert_eq "$(readlink "$HOME_DIR/hooks")" "$STORE/hooks" "repair: wrong target relinked"

# Keep local skills and add missing managed entries without replacing a collision.
rm "$HOME_DIR/skills"
mkdir -p "$HOME_DIR/skills/local" "$STORE/skills/managed" "$STORE/skills/local"
printf 'mine' > "$HOME_DIR/skills/local/SKILL.md"
ln -s "$TMP/elsewhere" "$HOME_DIR/skills/external"
WARNINGS=""
link_shared_assets "$HOME_DIR" "$STORE"
link_shared_assets "$HOME_DIR" "$STORE"
assert_eq "$(cat "$HOME_DIR/skills/local/SKILL.md")" "mine" "skills: preserve local collision"
assert_eq "$(readlink "$HOME_DIR/skills/managed")" "$STORE/skills/managed" "skills: add missing entry"
assert_eq "$(readlink "$HOME_DIR/skills/external")" "$TMP/elsewhere" "skills: preserve unrelated target"
assert_true '[[ "$WARNINGS" == *local* ]]' "skills: report conflicting name"
# --- stale link to a removed store entry is pruned ---
ln -s "$STORE/commands" "$HOME_DIR/commands"
link_shared_assets "$HOME_DIR" "$STORE"
assert_true '[[ ! -L "$HOME_DIR/commands" ]]' "prune: stale link removed"

# --- late-appearing store entry gets linked on a later run ---
mkdir -p "$STORE/commands"
link_shared_assets "$HOME_DIR" "$STORE"
assert_eq "$(readlink "$HOME_DIR/commands")" "$STORE/commands" "late: new store entry linked"

# --- real path with a managed name but no store counterpart is left alone ---
mkdir -p "$HOME_DIR/agents"
link_shared_assets "$HOME_DIR" "$STORE"
assert_true '[[ -d "$HOME_DIR/agents" && ! -L "$HOME_DIR/agents" ]]' "safety: real dir without store counterpart untouched"
rm -rf "$HOME_DIR/agents"

# --- store is never mutated by the linking path ---
before="$(find "$STORE" | sort | sha256sum)"
link_shared_assets "$HOME_DIR" "$STORE"
assert_eq "$(find "$STORE" | sort | sha256sum)" "$before" "safety: store tree unchanged"

# --- integration: setup_claude_home links shared assets from ISOLATED_CONFIG_DIR ---
mkdir -p "$TMP/repoB"; git -C "$TMP/repoB" init -q
out="$(
  cd "$TMP/repoB" || exit 1
  ISOLATED_HOMES_DIR="$TMP/homes" ISOLATED_CONFIG_DIR="$STORE" setup_claude_home >/dev/null 2>&1 || exit 1
  readlink "$CLAUDE_CONFIG_DIR/skills"
)"
assert_eq "$out" "$STORE/skills" "integration: setup_claude_home wires links"

# --- shared mode (explicit since the S5 default flip): no links in shared dir ---
out="$(
  export ICLAUDE_HOME_MODE=shared
  ISOLATED_CONFIG_DIR="$STORE" setup_isolated_config >/dev/null 2>&1 || exit 1
  find "$STORE" -maxdepth 1 -type l | wc -l
)"
assert_eq "$out" "0" "shared: no symlinks created in shared dir"

echo "shared-asset-links: PASS=$PASS FAIL=$FAIL"
[[ "$FAIL" == "0" ]]
