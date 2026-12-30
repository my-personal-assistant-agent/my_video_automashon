"""ভেতরের এজেন্ট: _llm প্রতি ধাপে একটি টুল বেছে নেয়। বাইরের এজেন্ট হলে এটা লাগে না, AGENT.md পড়ে CLI চালাবে।"""
import os, json
from . import tools

def run(project, request, steps=40, llm=None):
    if llm is None:
        from llm import _llm as llm
    with open(os.path.join(os.path.dirname(__file__), "AGENT.md"), encoding="utf-8") as f:
        guide = f.read()
    history = []
    for n in range(steps):
        ask = (f"{guide}\n\n## Tools\n" + "\n".join(s for _, s in tools.TOOLS.values()) +
               f"\n\n## Request\n{request}\n\n## Previous calls (newest last)\n" + "\n".join(history[-8:]) +
               '\n\nReply with ONE JSON object: {"tool": "name", "args": {...}} or {"done": "summary"}.')
        reply = llm(ask)
        if not isinstance(reply, dict) or "done" in reply:
            return {"done": (reply or {}).get("done") if isinstance(reply, dict) else str(reply), "steps": n}
        result = tools.call(project, reply.get("tool"), reply.get("args"))
        print(f"[{n + 1}] {reply.get('tool')} → {'ok' if not isinstance(result, dict) or result.get('ok', True) else 'ভুল'}")
        history.append(json.dumps({"call": reply, "result": result}, ensure_ascii=False)[:6000])
    return {"done": None, "steps": steps}
