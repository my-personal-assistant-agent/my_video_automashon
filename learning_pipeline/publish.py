"""শেষে একবারে production-consumable last-known-good artifact publish করে।"""
from __future__ import annotations
import datetime as dt
import json
import os
from pathlib import Path


def publish(dm, store, cache: str) -> dict:
    brief = dm.read("data/analysis/brief.json", {}) or {}
    playbook = store.safe_get("knowledge/playbook.json", {}) if store.enabled() else {}
    version = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    manifest = {
        "schema": "bangla-video-knowledge/v1",
        "version": version,
        "created_at": version,
        "status": "last-known-good",
        "producer": "learning_pipeline",
        "sources": ["data/analysis/brief.json", "knowledge/playbook.json", "knowledge/writer_profile.json", "knowledge/visual_profile.json", "skills/"],
        "quality": {"brief_present": bool(brief), "playbook_present": bool(playbook)},
    }
    if store.enabled():
        if brief:                      # খালি ফল দিয়ে আগের ভালো নির্দেশনা চাপা দেওয়া হয় না
            store.put("knowledge/brief.json", brief)
        store.put("knowledge/knowledge.json", {"manifest": manifest, "brief": brief, "playbook": playbook})
        store.put("knowledge/manifest.json", manifest)
    local = Path(cache) / "knowledge"
    local.mkdir(parents=True, exist_ok=True)
    (local / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest
