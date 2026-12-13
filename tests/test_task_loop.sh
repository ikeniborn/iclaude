#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp"
mkdir -p "$tmp/home"
if [[ -f icodex.sh ]]; then
  export ICODEX_SHARED_DIR="$PWD/.codex-isolated" ICODEX_HOME_DIR="$tmp/home"
  cp .codex-isolated/{config.toml,hooks.json} "$tmp/home/"
  source lib/plugin/loen.sh
  source lib/caveman/caveman.sh
  source lib/idd/idd.sh
  for i in 1 2; do
    ensure_loen_wiring
    ensure_caveman_wiring
    ensure_idd_wiring
    grep -F -A1 '[plugins."loen@ikeniborn"]' "$tmp/home/config.toml" | grep -q 'enabled = false'
  done
  config=hooks.json
else
  print_info() { :; }
  print_warning() { echo "$*" >&2; }
  source lib/config/env-map.sh
  source lib/config/isolated.sh
  seed_home_settings "$tmp/home" .claude-isolated
  for i in 1 2; do
    sync_home_settings "$tmp/home" .claude-isolated
    jq -e '.enabledPlugins["loen@iclaude"] == false' "$tmp/home/settings.json" >/dev/null
  done
  config=settings.json
fi
jq -e '.hooks | [.PreToolUse, .PostToolUse, .Stop] | all(.[]; [.[] | .hooks[] | select(.command | contains("loen-dispatch.py"))] | length == 1)' "$tmp/home/$config" >/dev/null
python3 tests/test_task_modes_loen.py
