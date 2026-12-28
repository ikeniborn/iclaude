#!/usr/bin/env python3
"""
Delivery Flow Permanent Local Backlog Spool (`v2.11.0`)

Worktree-independent, project-scoped temporary local storage for audit backlog updates
and newly discovered problems/steps when iWiki (or remote GitLab/GitHub wiki/tracker)
is temporarily unavailable.

Permanent path (outside Git repos and ephemeral worktrees):
  <ANTIGRAVITY_APP_DATA_DIR>/plugin_data/delivery-flow/backlog_spool/<project-key>/pending_backlog.jsonl

Never calls MCP tools directly (parent agent performs interactive iWiki/GitLab/GitHub writes
and marks entries synced only after verified persistence + wiki_lint).
"""

from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from typing import Any

VALID_KINDS = frozenset({"new_item", "actualize_task", "unblock_dependent", "close_existing"})
VALID_PRIORITIES = frozenset({"P0", "P1", "P2", "P3"})
VALID_AUDIT_STATUSES = frozenset({"passed", "failed", "not-verified"})
VALID_CONTOURS = frozenset({"PROD", "DEV-only"})
VALID_FALLBACK_TRACKERS = frozenset({"none", "gitlab", "github", "other"})

_TOPIC_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_SAFE_DOMAIN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_TOML_PRIMARY_RE = re.compile(r'(?m)^\s*primary\s*=\s*["\']([^"\']+)["\']')
_SECRET_RE = re.compile(
    r"(?:\b(?:[a-z0-9_-]*(?:api[-_]?key|access[-_]?token|auth[-_]?token|client[-_]?secret|private[-_]?key|secret[-_]?key)"
    r"|authorization|password|passwd|credential)\b\s*[:=]\s*\S+"
    r"|\bBearer\s+[A-Za-z0-9._~+/=-]{8,}"
    r"|-----BEGIN\s+[A-Z0-9 ]*PRIVATE KEY-----"
    r"|\b(?:ghp|gho|glpat|sk)-[A-Za-z0-9_-]{12,})",
    re.IGNORECASE,
)

GIT_TIMEOUT_SECONDS = 5.0
MAX_SYNCED_HISTORY = 200
MAX_TEXT_LEN = 2000


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _derive_app_data_dir(artifact_dir: str = "") -> str:
    env_dir = os.environ.get("ANTIGRAVITY_APP_DATA_DIR", "").strip()
    if env_dir:
        return env_dir
    if artifact_dir:
        norm = os.path.normpath(artifact_dir)
        parent = os.path.dirname(norm)
        if os.path.basename(parent) == "brain":
            return os.path.dirname(parent)
    return os.path.expanduser("~/.gemini/antigravity")


def _spool_base_dir(artifact_dir: str = "", app_data_dir: str = "") -> str:
    override = os.environ.get("DELIVERY_FLOW_BACKLOG_SPOOL_DIR", "").strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    base_app = (app_data_dir or "").strip() or _derive_app_data_dir(artifact_dir)
    return os.path.join(base_app, "plugin_data", "delivery-flow", "backlog_spool")


def _run_git(cwd: str, args: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", cwd, *args],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
        return proc.returncode, (proc.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def resolve_canonical_repo_root(cwd: str = "") -> str:
    """Resolve the main repository root shared across all Git worktrees of the same repo."""
    target = os.path.abspath(os.path.expanduser(cwd or os.getcwd()))
    if not os.path.isdir(target):
        return target
    rc_common, common_dir = _run_git(target, ["rev-parse", "--path-format=absolute", "--git-common-dir"])
    if rc_common != 0 or not common_dir:
        rc_common, common_rel = _run_git(target, ["rev-parse", "--git-common-dir"])
        if rc_common == 0 and common_rel:
            common_dir = os.path.abspath(os.path.join(target, common_rel))
    if rc_common == 0 and common_dir:
        real_common = os.path.realpath(common_dir)
        if os.path.basename(real_common) == ".git":
            return os.path.dirname(real_common)
        # Bare repo or unusual layout: fall back to --show-toplevel
    rc_top, toplevel = _run_git(target, ["rev-parse", "--show-toplevel"])
    if rc_top == 0 and toplevel:
        return os.path.realpath(toplevel)
    return os.path.realpath(target)


def _read_iwiki_primary(repo_root: str) -> str:
    if not repo_root:
        return ""
    toml_path = os.path.join(repo_root, ".iwiki.toml")
    if not os.path.isfile(toml_path) or os.path.islink(toml_path):
        return ""
    try:
        with open(toml_path, "r", encoding="utf-8", errors="replace") as fh:
            raw = fh.read(65536)
        m = _TOML_PRIMARY_RE.search(raw)
        if m:
            return m.group(1).strip()
    except OSError:
        return ""
    return ""


def resolve_project_key(cwd: str = "", primary_override: str = "") -> tuple[str, str, str]:
    """Return `(project_key, primary_domain, canonical_repo_root)`."""
    repo_root = resolve_canonical_repo_root(cwd)
    primary = (primary_override or "").strip() or _read_iwiki_primary(repo_root)
    if primary and _SAFE_DOMAIN_RE.fullmatch(primary) and primary not in (".", ".."):
        return f"iwiki-{primary}", primary, repo_root
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.basename(repo_root) or "project").strip(".-") or "project"
    base = base[:32]
    digest = hashlib.sha256(repo_root.encode("utf-8")).hexdigest()[:8]
    return f"repo-{base}-{digest}", primary, repo_root


def resolve_spool_paths(
    cwd: str = "",
    *,
    artifact_dir: str = "",
    app_data_dir: str = "",
    primary_override: str = "",
) -> dict[str, str]:
    project_key, primary_domain, repo_root = resolve_project_key(cwd, primary_override=primary_override)
    base_dir = _spool_base_dir(artifact_dir, app_data_dir=app_data_dir)
    proj_dir = os.path.join(base_dir, project_key)
    return {
        "project_key": project_key,
        "primary_domain": primary_domain,
        "repo_root": repo_root,
        "spool_dir": proj_dir,
        "spool_path": os.path.join(proj_dir, "pending_backlog.jsonl"),
        "lock_path": os.path.join(proj_dir, "pending_backlog.lock"),
    }


def _assert_not_symlink(path: str) -> None:
    if os.path.islink(path):
        raise ValueError(f"Refusing symlink path in backlog spool: {path}")


def _ensure_secure_dir(path: str) -> None:
    parts_to_check = []
    cur = os.path.abspath(path)
    while cur and cur != os.path.dirname(cur):
        parts_to_check.append(cur)
        if os.path.exists(cur):
            break
        cur = os.path.dirname(cur)
    for p in reversed(parts_to_check):
        if os.path.islink(p):
            raise ValueError(f"Refusing symlink ancestor in backlog spool: {p}")
    os.makedirs(path, mode=0o700, exist_ok=True)
    _assert_not_symlink(path)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _validate_clean_text(value: Any, field_name: str, *, required: bool = False, max_len: int = MAX_TEXT_LEN) -> str:
    if value is None:
        text = ""
    elif isinstance(value, str):
        text = " ".join(value.replace("\r", " ").replace("\n", " ").split()).strip()
    else:
        raise ValueError(f"{field_name} must be a string")
    if required and not text:
        raise ValueError(f"{field_name} is required and cannot be empty")
    if len(text) > max_len:
        raise ValueError(f"{field_name} exceeds max length {max_len}")
    if _SECRET_RE.search(text):
        raise ValueError(f"{field_name} appears to contain a secret/token; redact before spooling")
    return text


def _compute_entry_id(project_key: str, topic: str, kind: str, item_id: str, title: str, target_page: str) -> str:
    norm_key = (item_id or title).strip().lower()
    norm_key = re.sub(r"\s+", " ", norm_key)
    norm_page = target_page.strip().lower().removesuffix(".md")
    material = f"{project_key}\n{topic}\n{kind}\n{norm_key}\n{norm_page}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()[:16]


def _read_entries_unlocked(spool_path: str) -> tuple[list[dict[str, Any]], int]:
    """Read JSONL entries; return `(entries, corrupt_line_count)`."""
    if not os.path.exists(spool_path):
        return [], 0
    _assert_not_symlink(spool_path)
    entries: list[dict[str, Any]] = []
    corrupt = 0
    with open(spool_path, "r", encoding="utf-8", errors="replace") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict) and obj.get("entry_id"):
                    entries.append(obj)
                else:
                    corrupt += 1
            except json.JSONDecodeError:
                corrupt += 1
    return entries, corrupt


def _write_entries_atomic_unlocked(spool_dir: str, spool_path: str, entries: list[dict[str, Any]]) -> None:
    _ensure_secure_dir(spool_dir)
    if os.path.exists(spool_path):
        _assert_not_symlink(spool_path)

    # Keep all pending entries + bounded most-recent synced entries for traceability.
    pending = [e for e in entries if e.get("status") != "synced"]
    synced = [e for e in entries if e.get("status") == "synced"]
    synced.sort(key=lambda e: (str(e.get("synced_at") or e.get("updated_at") or ""), str(e.get("entry_id") or "")))
    if len(synced) > MAX_SYNCED_HISTORY:
        synced = synced[-MAX_SYNCED_HISTORY:]
    pending.sort(key=lambda e: (str(e.get("created_at") or ""), str(e.get("entry_id") or "")))
    ordered = pending + synced

    fd, tmp_path = tempfile.mkstemp(prefix=".pending_backlog.", suffix=".tmp", dir=spool_dir)
    try:
        os.chmod(tmp_path, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for item in ordered:
                fh.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, spool_path)
        os.chmod(spool_path, 0o600)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _with_spool_lock(paths: dict[str, str], fn):
    _ensure_secure_dir(paths["spool_dir"])
    lock_path = paths["lock_path"]
    if os.path.exists(lock_path):
        _assert_not_symlink(lock_path)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            os.chmod(lock_path, 0o600)
        except OSError:
            pass
        with os.fdopen(fd, "r+", encoding="utf-8") as lock_fh:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
            try:
                return fn()
            finally:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
    except Exception:
        raise


def normalize_record_payload(raw: dict[str, Any], paths: dict[str, str]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("record payload must be a JSON object")
    topic = _validate_clean_text(raw.get("topic"), "topic", required=True, max_len=64)
    if not _TOPIC_RE.fullmatch(topic) or len(topic) < 3:
        raise ValueError(f"topic must be canonical lowercase kebab-case (3-64 chars): {topic!r}")
    kind = _validate_clean_text(raw.get("kind") or "new_item", "kind", required=True, max_len=32)
    if kind not in VALID_KINDS:
        raise ValueError(f"kind must be one of {sorted(VALID_KINDS)}, got {kind!r}")
    priority = _validate_clean_text(raw.get("priority") or "P2", "priority", required=True, max_len=8).upper()
    if priority not in VALID_PRIORITIES:
        raise ValueError(f"priority must be one of {sorted(VALID_PRIORITIES)}, got {priority!r}")
    audit_status = _validate_clean_text(raw.get("audit_status") or "passed", "audit_status", required=True, max_len=24).lower()
    if audit_status not in VALID_AUDIT_STATUSES:
        raise ValueError(f"audit_status must be one of {sorted(VALID_AUDIT_STATUSES)}, got {audit_status!r}")
    contour = _validate_clean_text(raw.get("contour") or "PROD", "contour", required=True, max_len=16)
    if contour not in VALID_CONTOURS:
        raise ValueError(f"contour must be one of {sorted(VALID_CONTOURS)}, got {contour!r}")
    fallback_tracker = _validate_clean_text(
        raw.get("fallback_tracker") or "none", "fallback_tracker", required=True, max_len=16
    ).lower()
    if fallback_tracker not in VALID_FALLBACK_TRACKERS:
        raise ValueError(f"fallback_tracker must be one of {sorted(VALID_FALLBACK_TRACKERS)}, got {fallback_tracker!r}")

    item_id = _validate_clean_text(raw.get("item_id") or "", "item_id", required=False, max_len=80)
    title = _validate_clean_text(raw.get("title"), "title", required=True, max_len=240)
    details = _validate_clean_text(raw.get("details"), "details", required=True, max_len=MAX_TEXT_LEN)
    next_step = _validate_clean_text(raw.get("next_step") or "", "next_step", required=False, max_len=600)
    depends_on = _validate_clean_text(raw.get("depends_on") or "", "depends_on", required=False, max_len=240)
    target_page = _validate_clean_text(raw.get("target_page") or "", "target_page", required=False, max_len=200)
    fallback_ref = _validate_clean_text(raw.get("fallback_ref") or "", "fallback_ref", required=False, max_len=300)
    reason = _validate_clean_text(
        raw.get("reason") or "iwiki_unavailable", "reason", required=False, max_len=240
    )

    eid = _compute_entry_id(paths["project_key"], topic, kind, item_id, title, target_page)
    now = _utc_now()
    return {
        "schema_version": 1,
        "entry_id": eid,
        "status": "pending",
        "created_at": now,
        "updated_at": now,
        "project_key": paths["project_key"],
        "primary_domain": paths["primary_domain"],
        "topic": topic,
        "source_task_slug": f"reference/tasks/{topic}",
        "audit_status": audit_status,
        "contour": contour,
        "kind": kind,
        "item_id": item_id,
        "priority": priority,
        "title": title,
        "details": details,
        "next_step": next_step,
        "depends_on": depends_on,
        "target_page": target_page,
        "fallback_tracker": fallback_tracker,
        "fallback_ref": fallback_ref,
        "unavailable_reason": reason,
    }


def record_entries(
    payloads: list[dict[str, Any]],
    *,
    cwd: str = "",
    artifact_dir: str = "",
    app_data_dir: str = "",
    primary_override: str = "",
) -> dict[str, Any]:
    if not payloads:
        raise ValueError("at least one record payload is required")
    paths = resolve_spool_paths(
        cwd, artifact_dir=artifact_dir, app_data_dir=app_data_dir, primary_override=primary_override
    )
    normalized = [normalize_record_payload(p, paths) for p in payloads]

    def _op() -> dict[str, Any]:
        entries, corrupt = _read_entries_unlocked(paths["spool_path"])
        by_id = {str(e["entry_id"]): i for i, e in enumerate(entries)}
        recorded_ids: list[str] = []
        deduplicated_ids: list[str] = []
        for rec in normalized:
            eid = rec["entry_id"]
            if eid in by_id:
                idx = by_id[eid]
                prev = entries[idx]
                rec["created_at"] = prev.get("created_at") or rec["created_at"]
                entries[idx] = rec
                deduplicated_ids.append(eid)
            else:
                by_id[eid] = len(entries)
                entries.append(rec)
            recorded_ids.append(eid)
        _write_entries_atomic_unlocked(paths["spool_dir"], paths["spool_path"], entries)
        pending_count = sum(1 for e in entries if e.get("status") != "synced")
        return {
            "ok": True,
            "project_key": paths["project_key"],
            "primary_domain": paths["primary_domain"],
            "spool_path": paths["spool_path"],
            "entry_ids": recorded_ids,
            "deduplicated_ids": deduplicated_ids,
            "pending_count": pending_count,
            "corrupt_lines_ignored": corrupt,
        }

    return _with_spool_lock(paths, _op)


def mark_synced(
    entry_ids: list[str] | None = None,
    *,
    all_pending: bool = False,
    target_page: str = "",
    iwiki_revision: str = "",
    cwd: str = "",
    artifact_dir: str = "",
    app_data_dir: str = "",
    primary_override: str = "",
) -> dict[str, Any]:
    paths = resolve_spool_paths(
        cwd, artifact_dir=artifact_dir, app_data_dir=app_data_dir, primary_override=primary_override
    )
    clean_target = _validate_clean_text(target_page or "", "target_page", required=False, max_len=200)
    clean_rev = _validate_clean_text(iwiki_revision or "", "iwiki_revision", required=False, max_len=80)
    want_ids = {eid.strip() for eid in (entry_ids or []) if eid and eid.strip()}
    if not all_pending and not want_ids:
        raise ValueError("pass --entry-ids or --all-pending")

    def _op() -> dict[str, Any]:
        entries, corrupt = _read_entries_unlocked(paths["spool_path"])
        now = _utc_now()
        marked: list[str] = []
        already_synced: list[str] = []
        found_ids: set[str] = set()
        for item in entries:
            eid = str(item.get("entry_id") or "")
            if all_pending:
                if item.get("status") != "synced":
                    item["status"] = "synced"
                    item["synced_at"] = now
                    item["updated_at"] = now
                    if clean_target:
                        item["synced_target_page"] = clean_target
                    if clean_rev:
                        item["synced_revision"] = clean_rev
                    marked.append(eid)
            elif eid in want_ids:
                found_ids.add(eid)
                if item.get("status") == "synced":
                    already_synced.append(eid)
                else:
                    item["status"] = "synced"
                    item["synced_at"] = now
                    item["updated_at"] = now
                    if clean_target:
                        item["synced_target_page"] = clean_target
                    if clean_rev:
                        item["synced_revision"] = clean_rev
                    marked.append(eid)
        if marked:
            _write_entries_atomic_unlocked(paths["spool_dir"], paths["spool_path"], entries)
        missing_ids = sorted(want_ids - found_ids) if not all_pending else []
        pending_count = sum(1 for e in entries if e.get("status") != "synced")
        return {
            "ok": True,
            "project_key": paths["project_key"],
            "primary_domain": paths["primary_domain"],
            "spool_path": paths["spool_path"],
            "marked_synced": marked,
            "already_synced": already_synced,
            "missing_ids": missing_ids,
            "pending_count": pending_count,
            "corrupt_lines_ignored": corrupt,
        }

    return _with_spool_lock(paths, _op)


def inspect_spool(
    cwd: str = "",
    *,
    artifact_dir: str = "",
    app_data_dir: str = "",
    primary_override: str = "",
    include_synced: bool = False,
    max_preview: int = 10,
) -> dict[str, Any]:
    """Strictly read-only inspection of the permanent local backlog spool (fail-open safe)."""
    paths = resolve_spool_paths(
        cwd, artifact_dir=artifact_dir, app_data_dir=app_data_dir, primary_override=primary_override
    )
    spool_path = paths["spool_path"]
    if not os.path.exists(spool_path):
        return {
            "ok": True,
            "exists": False,
            "project_key": paths["project_key"],
            "primary_domain": paths["primary_domain"],
            "spool_path": spool_path,
            "pending_count": 0,
            "synced_count": 0,
            "topics": [],
            "entries": [],
            "corrupt_lines": 0,
        }
    entries, corrupt = _read_entries_unlocked(spool_path)
    pending = [e for e in entries if e.get("status") != "synced"]
    synced = [e for e in entries if e.get("status") == "synced"]
    pending.sort(key=lambda e: (str(e.get("created_at") or ""), str(e.get("entry_id") or "")))
    topics = sorted({str(e.get("topic") or "") for e in pending if e.get("topic")})
    shown = entries if include_synced else pending
    if max_preview > 0:
        shown = shown[:max_preview]
    return {
        "ok": True,
        "exists": True,
        "project_key": paths["project_key"],
        "primary_domain": paths["primary_domain"],
        "spool_path": spool_path,
        "pending_count": len(pending),
        "synced_count": len(synced),
        "topics": topics,
        "entries": shown,
        "corrupt_lines": corrupt,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Permanent local temporary backlog spool for Delivery Flow when iWiki is unavailable."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--path", action="store_true", help="Show permanent spool path and counts (read-only)")
    mode.add_argument("--list", action="store_true", help="List pending (or --all) spooled backlog entries")
    mode.add_argument("--record", action="store_true", help="Record one (or --stdin-json batch) backlog entry")
    mode.add_argument("--mark-synced", action="store_true", help="Mark entries synced after verified iWiki update")

    parser.add_argument("--cwd", default="", help="Project directory or any of its Git worktrees")
    parser.add_argument("--primary", default="", help="Optional explicit iWiki primary domain override")
    parser.add_argument("--all", action="store_true", help="For --list: include already synced entries")
    parser.add_argument("--stdin-json", action="store_true", help="For --record: read JSON object or array from stdin")

    parser.add_argument("--topic", default="", help="Canonical kebab-case task topic")
    parser.add_argument("--kind", default="new_item", choices=sorted(VALID_KINDS))
    parser.add_argument("--priority", default="P2", choices=sorted(VALID_PRIORITIES))
    parser.add_argument("--audit-status", default="passed", choices=sorted(VALID_AUDIT_STATUSES))
    parser.add_argument("--contour", default="PROD", choices=sorted(VALID_CONTOURS))
    parser.add_argument("--item-id", default="", help="Optional backlog ID (e.g. CERB-HA-2)")
    parser.add_argument("--title", default="", help="Short problem/step title")
    parser.add_argument("--details", default="", help="Verified facts and context")
    parser.add_argument("--next-step", default="", help="Concrete next action / acceptance condition")
    parser.add_argument("--depends-on", default="", help="Dependencies or unblocked items")
    parser.add_argument("--target-page", default="", help="Intended iWiki backlog page slug")
    parser.add_argument("--fallback-tracker", default="none", choices=sorted(VALID_FALLBACK_TRACKERS))
    parser.add_argument("--fallback-ref", default="", help="URL/ID if mirrored to GitLab/GitHub Wiki or Issues")
    parser.add_argument("--reason", default="iwiki_unavailable", help="Why iWiki update was deferred")

    parser.add_argument("--entry-ids", default="", help="Comma-separated entry_ids for --mark-synced")
    parser.add_argument("--all-pending", action="store_true", help="For --mark-synced: mark all pending entries synced")
    parser.add_argument("--iwiki-revision", default="", help="Optional iWiki revision recorded on sync")

    args = parser.parse_args(argv)
    try:
        if args.path:
            res = inspect_spool(args.cwd, primary_override=args.primary, max_preview=0)
            res.pop("entries", None)
        elif args.list:
            res = inspect_spool(args.cwd, primary_override=args.primary, include_synced=args.all, max_preview=0)
        elif args.record:
            if args.stdin_json:
                raw_in = sys.stdin.read()
                parsed = json.loads(raw_in) if raw_in.strip() else None
                payloads = parsed if isinstance(parsed, list) else ([parsed] if isinstance(parsed, dict) else [])
            else:
                payloads = [
                    {
                        "topic": args.topic,
                        "kind": args.kind,
                        "priority": args.priority,
                        "audit_status": args.audit_status,
                        "contour": args.contour,
                        "item_id": args.item_id,
                        "title": args.title,
                        "details": args.details,
                        "next_step": args.next_step,
                        "depends_on": args.depends_on,
                        "target_page": args.target_page,
                        "fallback_tracker": args.fallback_tracker,
                        "fallback_ref": args.fallback_ref,
                        "reason": args.reason,
                    }
                ]
            res = record_entries(payloads, cwd=args.cwd, primary_override=args.primary)
        else:
            ids = [x.strip() for x in args.entry_ids.split(",") if x.strip()]
            res = mark_synced(
                ids,
                all_pending=args.all_pending,
                target_page=args.target_page,
                iwiki_revision=args.iwiki_revision,
                cwd=args.cwd,
                primary_override=args.primary,
            )
    except (ValueError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
