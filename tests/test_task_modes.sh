#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp"
if [[ -f icodex.sh ]]; then
  H=.codex-isolated
  export ICODEX_ROOT="$PWD" ICODEX_SHARED_DIR="$PWD/$H" ICODEX_HOME_DIR="$tmp/home"
  mkdir -p "$ICODEX_HOME_DIR"
  cp "$H/config.toml" "$ICODEX_HOME_DIR/"
  source lib/plugin/superpowers.sh
  source lib/plugin/loen.sh
  capture() {
    ensure_superpowers_wiring
    ensure_loen_wiring
    grep -A1 '^\[plugins\.' "$ICODEX_HOME_DIR/config.toml"
    ls -1 "$ICODEX_HOME_DIR/skills"
    jq -r '.hooks[][]?.hooks[]?.command' "$H/hooks.json"
  }
else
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
fi
case ${1:-baseline} in
  baseline)
    test -s "$H/AGENTS.md"
    wc -c "$H/AGENTS.md"
    capture > "$tmp/first"
    capture > "$tmp/second"
    diff -u "$tmp/first" "$tmp/second"
    cat "$tmp/first"
    ;;
  *) exit 2 ;;
esac
