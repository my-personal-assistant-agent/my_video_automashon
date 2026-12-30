"""শুধু learning GitHub workflow-এ চালানোর entrypoint।"""
from __future__ import annotations
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "video_engine")
if ENGINE not in sys.path:
    sys.path.insert(0, ENGINE)

import data_manager
import researcher
import analyst
from learning import loop, strategy, profile
from tools import hf_tools
from .publish import publish
from .retention import prune_cache


def update_scoreboard() -> None:
    """শেখার এলগরিদম: আসল ফল → knowledge/scoreboard.json। ব্যর্থ হলে আগের বোর্ড থাকে"""
    try:
        if not hf_tools.enabled():
            return
        records = [record for _, record in hf_tools.records(limit=200)]
        own = strategy.learn(records, data_manager.read("data/own/videos.json", {}))
        board = strategy.combine(strategy.learn_public(hf_tools.safe_get("knowledge/index.json", [])), own)
        if board["videos_used"]:
            data_manager.write("knowledge/scoreboard.json", board)
        print("Scoreboard: viral videos =", board["public_videos"], "| own videos =", board["own_videos_used"])
    except Exception as exc:
        print("Scoreboard update failed:", repr(exc))


def main() -> int:
    # এই pull/push কেবল learning workflow-এ; production runner-এ এগুলোর কোনো call নেই।
    data_manager.pull()
    try:
        os.environ["FORCE_RESEARCH"] = os.environ.get("FORCE_RESEARCH", "1")
        researcher.run()
        loop.run()
        analyst.run()
        update_scoreboard()
        profile.update()
        prune_cache(data_manager.CACHE)
        manifest = publish(data_manager, hf_tools, data_manager.CACHE)
        data_manager.push()
        print("Learning snapshot published:", manifest["version"])
        return 0
    except Exception as exc:
        print("Learning workflow failed; previous production snapshot is preserved:", repr(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
