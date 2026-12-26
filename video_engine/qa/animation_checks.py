"""রেন্ডারের আগে ব্রাউজার থেকে মাপ (stage.probe) নিয়ে যাচাই; LLM ছাড়া"""

def sample_frames(total, step=5):
    return list(range(0, total, step))

def check(samples, width=1080):
    """samples: probe()-এর তালিকা। ফল: {foot_contact, prop_interaction, in_frame, collision, speaker_visible, issues}"""
    res = {k: "pass" for k in ("foot_contact", "prop_interaction", "in_frame", "collision", "speaker_visible")}
    issues = []
    def fail(key, text):
        res[key] = "fail"
        if len([i for i in issues if i.startswith(key)]) < 3:
            issues.append(f"{key}: {text}")
    for s in samples:
        for a in s["actors"]:
            if "h" not in a:
                continue
            at = f"{a['id']} t={s['t']:.1f}"
            if not a["walk"] and not a["sit"] and a["alpha"] > .9 and not -.02 <= a["foot_gap"] <= .12:
                fail("foot_contact", f"{at} gap={a['foot_gap']:.2f}")
            if a.get("hand_err") is not None and a["hand_err"] > .09:
                fail("prop_interaction", f"{at} হাত {a['hand_err']:.2f} দূরে")
            if a["speaking"]:
                if a["alpha"] < .9:
                    fail("speaker_visible", at)
                if not 0 <= a["x"] <= width:
                    fail("in_frame", f"{at} x={a['x']:.0f}")
            if a.get("blocked"):
                fail("collision", at)
    res["issues"] = issues
    return res

SERIOUS = ("in_frame", "speaker_visible", "prop_interaction")

def serious(result):
    return any(result[k] == "fail" for k in SERIOUS)
