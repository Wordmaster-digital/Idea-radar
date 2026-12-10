"""Dated JSON state: what was already sent, and today's delivery receipts."""
import json
import os
from datetime import date, timedelta
from pathlib import Path


def empty():
    return {"version": 1, "seen": {}, "deliveries": {}}


def load(path, today, ttl_days):
    path = Path(path)
    if not path.exists():
        return empty()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError("발송 기록 파일을 읽을 수 없습니다. 파일을 보존한 채 확인해야 합니다") from None
    if (not isinstance(data, dict) or data.get("version") != 1
            or not isinstance(data.get("seen"), dict) or not isinstance(data.get("deliveries"), dict)):
        raise RuntimeError("발송 기록 형식이 올바르지 않습니다")
    cutoff = today - timedelta(days=ttl_days)
    kept = {}
    for key, stamp in data["seen"].items():
        try:
            if date.fromisoformat(stamp) > cutoff:
                kept[key] = stamp
        except (TypeError, ValueError):
            continue
    data["seen"] = kept
    return data


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)


def is_seen(data, key):
    return key in data["seen"]


def mark(data, keys, today):
    for key in keys:
        data["seen"][key] = today.isoformat()


def delivered(data, group, today):
    receipt = data["deliveries"].get(group) or {}
    return receipt.get("date") == today.isoformat()


def record_delivery(data, group, today, message_id):
    data["deliveries"][group] = {"date": today.isoformat(), "message_id": str(message_id)}
