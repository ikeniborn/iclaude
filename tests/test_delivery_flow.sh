#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=.claude-isolated
skills=$root/skills
ref=$skills/flow-01-task/references/delivery-flow.md

stage() {
  local file=$skills/$1/SKILL.md
  grep -Fxq "name: $1" "$file"
  grep -Fq 'references/delivery-flow.md' "$file"
  test -s "$ref"
  shift
  for term in "$@"; do
    grep -Fq "$term" "$file" || { echo "$file lacks $term" >&2; exit 1; }
  done
}

review() {
  stage flow-01-task 'Review Ready' 'Review Not Ready' 'PR/MR'
  stage flow-02-review 'Review Ready' 'DEV Ready' 'DEV Not Ready'
  diff -u - <(grep -E '^\| (Critical|High|Medium|Low) ' "$ref") <<'ROWS'
| Critical | Critical | Critical | High |
| High | High | High | Medium |
| Medium | High | Medium | Low |
| Low | Medium | Low | Low |
ROWS
}

delivery() {
  stage flow-03-dev 'DEV Ready' 'DEV Deployed' 'DEV Deploy Failed' approval
  stage flow-04-dev-test 'DEV Deployed' 'PROD Ready' 'Not Ready' runbook approval
  stage flow-05-prod 'PROD Ready' 'PROD: Success' 'Rolled Back' Failed 'Not Verified' approval
}

for check in ${1:-review delivery}; do
  case $check in
    review|delivery) "$check" ;;
    *) exit 2 ;;
  esac
done
