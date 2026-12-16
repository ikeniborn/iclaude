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
  grep -Fq "stage, attempt and operation" "$ref"
  grep -Fq "optimization tool" "$ref"
  grep -Fq "deterministic code" "$ref"
  grep -Fq "Never delegate review" "$ref"
  grep -Fq "mock selection" "$ref"
  grep -Fq "Verify every operator edit" "$ref"
  stage flow-01-task 'Review Ready' 'Review Not Ready' 'PR/MR' 'operator tool' 'mock selection'
  stage flow-02-review 'Review Ready' 'DEV Ready' 'DEV Not Ready' 'never delegate code or test review'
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
  stage flow-05-prod 'separate release PR/MR' 'Never move an existing tag' 'PROD Ready' 'PROD: Success' 'Rolled Back' Failed 'Not Verified' approval
}

closure() {
  stage flow-06-prod-test 'PROD: Success' Audit Passed Failed Effect Achieved 'Partially Achieved' 'Not Achieved' 'Not Verified' mandatory
  stage flow-07-done 'DEV-only' 'DEV Deployed' 'PROD Ready' 'skip 04' 'PROD: Success' mandatory spool lint Closed
}

hooks() {
  python3 tests/test_flow_gate.py
}

routing() {
  local rules=$root/AGENTS.md
  grep -Fq 'Use Flow by default for new development tasks.' "$rules"
  if grep -Fq 'Use direct by default' "$rules"; then exit 1; fi
  grep -Fq '/flow-01-task' "$rules"
  grep -Fq 'ordinary reply' "$rules"
  grep -Fq 'explicit next stage' "$rules"
  grep -Fq 'missing legacy' "$rules"
}

usage() {
  grep -Fq '/flow-01-task' README.md
  grep -Fq '/flow-07-done' README.md
}

for check in ${1:-review delivery closure hooks routing usage}; do
  case $check in
    review|delivery|closure|hooks|routing|usage) "$check" ;;
    *) exit 2 ;;
  esac
done
