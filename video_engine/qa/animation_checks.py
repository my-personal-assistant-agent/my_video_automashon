"""ব্রাউজার থেকে মাপ (stage.probe) নিয়ে কড়া যাচাই; LLM ছাড়া। যেকোনো ব্যর্থতা মানে দৃশ্য ব্যর্থ।"""

import frame

KEYS = ("foot_contact", "foot_slide", "prop_interaction", "in_frame", "collision", "speaker_visible",
        "actions_done", "object_states", "path", "rig",
        "attach", "effects")

class ActionError(RuntimeError):
    """চাওয়া action দেখানো যায়নি"""
    def __init__(self, scene, issues):
        super().__init__(f"দৃশ্য {scene}: {issues[:4]}")
        self.scene, self.issues = scene, issues

def sample_frames(total, step=4):
    return sorted(set(range(0, total, step)) | {total - 1})

def expected_states(timeline):
    """ঘটনা অনুযায়ী দৃশ্য শেষে কোন বস্তুর কী অবস্থা হওয়ার কথা"""
    out = {}
    for e in sorted(timeline["events"], key=lambda e: e["t"]):
        out[e["object"]] = {"open": "open", "close": "closed", "hold": "held", "place": "placed", "stow": "stowed"}.get(e["kind"], e.get("value"))
    return out

def check(samples, timeline=None, width=None):
    width = width or frame.size()[0]
    res, issues = {k: "pass" for k in KEYS}, []
    def fail(key, text):
        res[key] = "fail"
        if len([i for i in issues if i.startswith(key)]) < 3:
            issues.append(f"{key}: {text}")
    seen, prev, shown = set(), {}, set()
    for s in samples:
        for bad in s.get("path_failed") or []:
            fail("path", f"{bad}: হাঁটার পথ নেই")
        standing = []
        shown |= set(s.get("effects") or [])
        for x in s.get("attach") or []:
            if x["error"] > .06:
                fail("attach", f"{x['who']} t={s['t']:.1f} ধরা ছুটে গেছে ({x['error']:.2f})")
        for a in s["actors"]:
            if "h" not in a:
                continue
            at = f"{a['id']} t={s['t']:.1f}"
            seen.update((a["id"], x) for x in [a["action"], *a.get("actions", [])])
            if a.get("limbs") is False and timeline and any(x["id"] == a["id"] and x["actions"] for x in timeline["actors"]):
                fail("rig", f"{a['id']}: হাত-পা নড়ানোর রিগ নেই")
            if not a["walk"] and not a["sit"] and a["alpha"] > .9 and not -.02 <= a["foot_gap"] <= .12:
                fail("foot_contact", f"{at} gap={a['foot_gap']:.2f}")
            p = a.get("plant")
            old = prev.get(a["id"])
            if p and old and old["key"] == p["key"] and abs(p["x"] - old["x"]) > .012:
                fail("foot_slide", f"{at} পা {abs(p['x'] - old['x']):.3f} সরেছে")
            prev[a["id"]] = p
            if a.get("hand_err") is not None and a["hand_err"] > .09:
                fail("prop_interaction", f"{at} হাত {a['hand_err']:.2f} দূরে")
            if a["speaking"]:
                if a["alpha"] < .9:
                    fail("speaker_visible", at)
                if not 0 <= a["x"] <= width:
                    fail("in_frame", f"{at} x={a['x']:.0f}")
            if a.get("blocked"):
                fail("collision", f"{at} আসবাবের ভেতর")
            if a["alpha"] > .9 and not a["walk"] and not a["sit"]:
                standing.append(a)
        for i, a in enumerate(standing):
            for b in standing[i + 1:]:
                if abs(a["x"] - b["x"]) < .08 * min(a["h"], b["h"]) and abs(a["v"] - b["v"]) < .02:
                    fail("collision", f"{a['id']} ও {b['id']} একে অন্যের ভেতর")
    if timeline:
        for name in timeline.get("effects") or []:
            if name not in shown:
                fail("effects", f"{name} দেখা যায়নি")
        for actor in timeline["actors"]:
            for x in actor["actions"]:
                if x["t1"] - x["t0"] >= .2 and (actor["id"], x["type"]) not in seen:
                    fail("actions_done", f"{actor['id']}: {x['type']} দেখা যায়নি")
        final = samples[-1].get("objects", {})
        for oid, state in expected_states(timeline).items():
            if final.get(oid, {}).get("state") != state:
                fail("object_states", f"{oid}: {final.get(oid, {}).get('state')} ≠ {state}")
    res["issues"] = issues
    return res

def failed(result):
    return any(result[k] == "fail" for k in KEYS)
