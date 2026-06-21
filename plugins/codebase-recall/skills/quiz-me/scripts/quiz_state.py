#!/usr/bin/env python3
"""Deterministic state helper for the quiz-me skill.

The script deliberately does not inspect source code or judge answers. The agent owns
those tasks; this helper only stores items, schedules reviews, and records history.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = 1
RESULTS = ("again", "hard", "good", "easy")
BOX_INTERVAL_DAYS = (0, 1, 3, 7, 14, 30, 60)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def from_iso(value: str | None) -> datetime:
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SystemExit(f"Invalid ISO timestamp: {value}") from exc


def resolve_store(raw: str) -> Path:
    return Path(raw).expanduser().resolve()


def items_path(store: Path) -> Path:
    return store / "items.json"


def reviews_path(store: Path) -> Path:
    return store / "reviews.jsonl"


def sessions_path(store: Path) -> Path:
    return store / "sessions.jsonl"


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(path)


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return default
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc


def append_jsonl(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(data, sort_keys=True) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid JSONL in {path} at line {line_number}: {exc}") from exc
    return rows


def ensure_store(store: Path) -> None:
    store.mkdir(parents=True, exist_ok=True)
    if not items_path(store).exists():
        write_json(items_path(store), {"schema_version": SCHEMA_VERSION, "items": []})
    reviews_path(store).touch(exist_ok=True)
    sessions_path(store).touch(exist_ok=True)


def parse_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    return sorted({tag.strip() for tag in raw.split(",") if tag.strip()})


def normalize(value: str) -> str:
    return " ".join(value.strip().lower().split())


def item_id(target: str) -> str:
    digest = hashlib.sha256(normalize(target).encode("utf-8")).hexdigest()[:12]
    return f"q_{digest}"


def box_from_legacy_interval(value: Any) -> int:
    try:
        interval = float(value)
    except (TypeError, ValueError):
        return 0
    candidates = [index for index, days in enumerate(BOX_INTERVAL_DAYS) if days <= interval]
    return max(candidates, default=0)


def migrate_item(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize the initial implementation's item shape without losing history."""
    prompt = str(raw.get("prompt") or raw.get("front") or "").strip()
    answer = str(raw.get("answer") or raw.get("back") or "").strip()
    target = str(raw.get("target") or prompt).strip()
    created_at = str(raw.get("created_at") or to_iso(now_utc()))
    updated_at = str(raw.get("updated_at") or created_at)
    identifier = str(raw.get("id") or item_id(target))
    status = str(raw.get("status") or "active")
    if status not in {"active", "retired"}:
        status = "active"

    return {
        "id": identifier,
        "target": target,
        "prompt": prompt,
        "answer": answer,
        "source": str(raw.get("source") or ""),
        "tags": sorted(set(raw.get("tags") or [])),
        "status": status,
        "box": max(
            0,
            min(
                len(BOX_INTERVAL_DAYS) - 1,
                int(raw.get("box", box_from_legacy_interval(raw.get("interval_days")))),
            ),
        ),
        "due_at": str(raw.get("due_at") or created_at),
        "created_at": created_at,
        "updated_at": updated_at,
        "last_reviewed_at": raw.get("last_reviewed_at"),
        "last_result": raw.get("last_result"),
        "reviews": int(raw.get("reviews", 0)),
        "misses": int(raw.get("misses", raw.get("lapses", 0))),
        "verified_at_head": str(raw.get("verified_at_head") or ""),
        "retired_reason": str(raw.get("retired_reason") or ""),
    }


def load_items(store: Path) -> list[dict[str, Any]]:
    ensure_store(store)
    data = read_json(items_path(store), {"schema_version": SCHEMA_VERSION, "items": []})
    items = [migrate_item(item) for item in data.get("items", [])]
    if data.get("schema_version") != SCHEMA_VERSION or items != data.get("items", []):
        save_items(store, items)
    return items


def save_items(store: Path, items: list[dict[str, Any]]) -> None:
    write_json(items_path(store), {"schema_version": SCHEMA_VERSION, "items": items})


def emit(data: Any) -> None:
    print(json.dumps(data, indent=2, sort_keys=True))


def matches_tag(item: dict[str, Any], tag: str | None) -> bool:
    return not tag or tag in item.get("tags", [])


def due_items(items: Iterable[dict[str, Any]], limit: int, tag: str | None) -> list[dict[str, Any]]:
    now = now_utc()
    due = [
        item
        for item in items
        if item.get("status") == "active"
        and matches_tag(item, tag)
        and from_iso(item.get("due_at")) <= now
    ]
    due.sort(
        key=lambda item: (
            0 if item.get("last_result") in {"again", "hard"} else 1,
            from_iso(item.get("due_at")),
            -int(item.get("misses", 0)),
            int(item.get("reviews", 0)),
        )
    )
    return due[:limit]


def recent_rows(path: Path, limit: int) -> list[dict[str, Any]]:
    return read_jsonl(path)[-limit:]


def cmd_context(args: argparse.Namespace) -> None:
    store = resolve_store(args.store)
    items = load_items(store)
    misses = [row for row in read_jsonl(reviews_path(store)) if row.get("result") in {"again", "hard"}]
    emit(
        {
            "store": str(store),
            "due": due_items(items, args.limit, args.tag),
            "recent_sessions": recent_rows(sessions_path(store), args.limit),
            "recent_misses": misses[-args.limit :],
        }
    )


def cmd_due(args: argparse.Namespace) -> None:
    store = resolve_store(args.store)
    emit(due_items(load_items(store), args.limit, args.tag))


def cmd_upsert(args: argparse.Namespace) -> None:
    store = resolve_store(args.store)
    items = load_items(store)
    identifier = item_id(args.target)
    existing = next(
        (
            item
            for item in items
            if item["id"] == identifier or normalize(item.get("target", "")) == normalize(args.target)
        ),
        None,
    )
    timestamp = to_iso(now_utc())
    fields = {
        "target": args.target.strip(),
        "prompt": args.prompt.strip(),
        "answer": args.answer.strip(),
        "source": args.source.strip(),
        "tags": parse_tags(args.tags),
        "verified_at_head": args.verified_at.strip(),
        "updated_at": timestamp,
        "status": "active",
        "retired_reason": "",
    }

    if existing:
        existing.update(fields)
        save_items(store, items)
        emit({"status": "updated", "item": existing})
        return

    item = {
        "id": identifier,
        **fields,
        "box": 0,
        "due_at": timestamp,
        "created_at": timestamp,
        "last_reviewed_at": None,
        "last_result": None,
        "reviews": 0,
        "misses": 0,
    }
    items.append(item)
    save_items(store, items)
    emit({"status": "created", "item": item})


def next_schedule(result: str, current_box: int, reviewed_at: datetime) -> tuple[int, datetime]:
    if result == "again":
        return 0, reviewed_at
    if result == "hard":
        return max(0, current_box - 1), reviewed_at + timedelta(days=1)
    increment = 1 if result == "good" else 2
    next_box = min(len(BOX_INTERVAL_DAYS) - 1, current_box + increment)
    return next_box, reviewed_at + timedelta(days=BOX_INTERVAL_DAYS[next_box])


def cmd_review(args: argparse.Namespace) -> None:
    store = resolve_store(args.store)
    items = load_items(store)
    item = next((candidate for candidate in items if candidate["id"] == args.id), None)
    if not item:
        raise SystemExit(f"Unknown item id: {args.id}")
    if item.get("status") != "active":
        raise SystemExit(f"Cannot review retired item: {args.id}")

    reviewed_at = now_utc()
    next_box, next_due = next_schedule(args.result, int(item.get("box", 0)), reviewed_at)
    item["box"] = next_box
    item["due_at"] = to_iso(next_due)
    item["last_reviewed_at"] = to_iso(reviewed_at)
    item["last_result"] = args.result
    item["reviews"] = int(item.get("reviews", 0)) + 1
    item["updated_at"] = to_iso(reviewed_at)
    if args.result == "again":
        item["misses"] = int(item.get("misses", 0)) + 1

    save_items(store, items)
    event = {
        "reviewed_at": to_iso(reviewed_at),
        "id": item["id"],
        "target": item["target"],
        "prompt": item["prompt"],
        "answer": item["answer"],
        "source": item.get("source", ""),
        "result": args.result,
        "user_answer": args.user_answer,
        "correction": args.correction,
        "next_due_at": item["due_at"],
        "box": item["box"],
    }
    append_jsonl(reviews_path(store), event)
    emit({"status": "reviewed", "item": item})


def cmd_update(args: argparse.Namespace) -> None:
    store = resolve_store(args.store)
    items = load_items(store)
    item = next((candidate for candidate in items if candidate["id"] == args.id), None)
    if not item:
        raise SystemExit(f"Unknown item id: {args.id}")

    for argument, field in (
        (args.prompt, "prompt"),
        (args.answer, "answer"),
        (args.source, "source"),
        (args.verified_at, "verified_at_head"),
    ):
        if argument is not None:
            item[field] = argument.strip()
    if args.tags is not None:
        item["tags"] = parse_tags(args.tags)
    if args.requeue:
        item["box"] = 0
        item["due_at"] = to_iso(now_utc())
    item["updated_at"] = to_iso(now_utc())
    save_items(store, items)
    emit({"status": "updated", "item": item})


def cmd_retire(args: argparse.Namespace) -> None:
    store = resolve_store(args.store)
    items = load_items(store)
    item = next((candidate for candidate in items if candidate["id"] == args.id), None)
    if not item:
        raise SystemExit(f"Unknown item id: {args.id}")
    item["status"] = "retired"
    item["retired_reason"] = args.reason.strip()
    item["updated_at"] = to_iso(now_utc())
    save_items(store, items)
    emit({"status": "retired", "item": item})


def cmd_log_session(args: argparse.Namespace) -> None:
    counts = (args.correct, args.partial, args.missed, args.skipped)
    if any(count < 0 for count in counts) or args.asked < 0:
        raise SystemExit("Session counts must be non-negative.")
    if sum(counts) != args.asked:
        raise SystemExit("correct + partial + missed + skipped must equal asked.")

    store = resolve_store(args.store)
    ensure_store(store)
    entry = {
        "logged_at": to_iso(now_utc()),
        "focus": args.focus,
        "asked": args.asked,
        "correct": args.correct,
        "partial": args.partial,
        "missed": args.missed,
        "skipped": args.skipped,
        "git_head": args.git_head,
        "notes": args.notes,
    }
    append_jsonl(sessions_path(store), entry)
    emit({"status": "logged", "session": entry})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage quiz-me spaced-review state.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    context = subparsers.add_parser("context", help="Show due items and recent history.")
    context.add_argument("--store", required=True)
    context.add_argument("--limit", type=int, default=3)
    context.add_argument("--tag")
    context.set_defaults(func=cmd_context)

    due = subparsers.add_parser("due", help="List due active items.")
    due.add_argument("--store", required=True)
    due.add_argument("--limit", type=int, default=3)
    due.add_argument("--tag")
    due.set_defaults(func=cmd_due)

    upsert = subparsers.add_parser("upsert", help="Create or refresh one understanding target.")
    upsert.add_argument("--store", required=True)
    upsert.add_argument("--target", required=True)
    upsert.add_argument("--prompt", required=True)
    upsert.add_argument("--answer", required=True)
    upsert.add_argument("--source", default="")
    upsert.add_argument("--tags", default="")
    upsert.add_argument("--verified-at", default="")
    upsert.set_defaults(func=cmd_upsert)

    review = subparsers.add_parser("review", help="Record and schedule one answered item.")
    review.add_argument("--store", required=True)
    review.add_argument("--id", required=True)
    review.add_argument("--result", required=True, choices=RESULTS)
    review.add_argument("--user-answer", default="")
    review.add_argument("--correction", default="")
    review.set_defaults(func=cmd_review)

    update = subparsers.add_parser("update", help="Rewrite or revalidate an existing item.")
    update.add_argument("--store", required=True)
    update.add_argument("--id", required=True)
    update.add_argument("--prompt")
    update.add_argument("--answer")
    update.add_argument("--source")
    update.add_argument("--tags")
    update.add_argument("--verified-at")
    update.add_argument("--requeue", action="store_true")
    update.set_defaults(func=cmd_update)

    retire = subparsers.add_parser("retire", help="Retire an obsolete or bad item.")
    retire.add_argument("--store", required=True)
    retire.add_argument("--id", required=True)
    retire.add_argument("--reason", required=True)
    retire.set_defaults(func=cmd_retire)

    session = subparsers.add_parser("log-session", help="Append a compact session summary.")
    session.add_argument("--store", required=True)
    session.add_argument("--focus", default="general")
    session.add_argument("--asked", required=True, type=int)
    session.add_argument("--correct", required=True, type=int)
    session.add_argument("--partial", default=0, type=int)
    session.add_argument("--missed", default=0, type=int)
    session.add_argument("--skipped", default=0, type=int)
    session.add_argument("--git-head", default="")
    session.add_argument("--notes", default="")
    session.set_defaults(func=cmd_log_session)

    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
