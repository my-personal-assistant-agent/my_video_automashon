"""Learning cache-এর duplicate/অপ্রয়োজনীয় data কমানোর policy।"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prune_cache(cache: str, *, keep_discarded: int = 500) -> dict:
    """নিরাপদভাবে duplicate JSON সরায়; canonical knowledge/brief কখনো মুছে না।"""
    root = Path(cache)
    removed = []
    seen = {}
    for path in sorted(root.rglob("*.json")) if root.exists() else []:
        rel = path.relative_to(root).as_posix()
        if rel in {"knowledge/knowledge.json", "knowledge/brief.json", "knowledge/manifest.json"}:
            continue
        try:
            digest = _digest(path)
        except OSError:
            continue
        if digest in seen and (rel.startswith("data/") or rel.startswith("records/")):
            try:
                path.unlink()
                removed.append(rel)
            except OSError:
                pass
        else:
            seen[digest] = rel
    discarded = root / "data/analysis/discarded.json"
    if discarded.exists():
        try:
            rows = json.loads(discarded.read_text(encoding="utf-8"))
            if isinstance(rows, list) and len(rows) > keep_discarded:
                discarded.write_text(json.dumps(rows[-keep_discarded:], ensure_ascii=False, indent=2), encoding="utf-8")
        except (OSError, ValueError, TypeError):
            pass
    return {"removed_duplicates": removed, "count": len(removed)}
