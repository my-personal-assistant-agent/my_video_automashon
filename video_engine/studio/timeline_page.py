"""টাইমলাইন দেখার স্থির HTML: শট ধরে ক্যামেরা, প্রতিটি চরিত্র, ইফেক্ট ও অডিওর আলাদা সারি; ভুল জায়গা লাল"""
from html import escape

CSS = """:root{--bg:#eef1ee;--ink:#17221d;--mute:#5c6b63;--lane:#dde3de;--act:#2f6f5e;--cam:#5a5f9e;--aud:#9a6a1f;--fx:#86508a;--bad:#c4321f;--on:#fff}
@media(prefers-color-scheme:dark){:root{--bg:#121a17;--ink:#e3ebe6;--mute:#93a39a;--lane:#1f2b26;--act:#3f8f79;--cam:#6f75bd;--aud:#b0812f;--fx:#9d66a1;--bad:#e8533f;--on:#fff}}
body{margin:0;padding:20px;background:var(--bg);color:var(--ink);font:14px/1.5 'Noto Sans Bengali',sans-serif}
h1{font-size:22px}h2{font-size:16px;margin:28px 0 8px}.wrap{overflow-x:auto}.g{min-width:640px}
.row{display:grid;grid-template-columns:120px 1fr;gap:8px;margin:3px 0}.track{position:relative;height:28px;background:var(--lane);border-radius:3px}
.b{position:absolute;top:2px;bottom:2px;overflow:hidden;white-space:nowrap;padding:0 4px;border-radius:2px;color:var(--on);font-size:12px;box-sizing:border-box}
.cam{background:var(--cam)}.act{background:var(--act)}.aud{background:var(--aud)}.fx{background:var(--fx)}
.bad{background:var(--bad)}.zone{position:absolute;top:0;bottom:0;background:var(--bad);opacity:.35}
.ruler{position:relative;height:18px;color:var(--mute);font-size:11px}.ruler span{position:absolute}
ul{color:var(--bad);padding-left:18px}p{color:var(--mute)}"""

def page(title, shots):
    """shots: [{id, summary, duration, camera, actors:[ids], spans, talk, effects, errors}]"""
    out = [f'<!doctype html><html lang="bn"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
           f'<title>{escape(title)}</title><style>{CSS}</style><h1>{escape(title)}</h1>']
    for s in shots:
        D = s["duration"] or 1
        pct = lambda t: max(0, min(100, t / D * 100))

        def bar(cls, a, b, text):
            return f'<div class="b {cls}" style="left:{pct(a):.2f}%;width:{max(pct(b) - pct(a), .6):.2f}%" title="{escape(text)} ({a:.2f}-{b:.2f}s)">{escape(text)}</div>'

        def lane(label, bars, who=None):
            zones = "".join(f'<div class="zone" style="left:{pct(e["t"][0]):.2f}%;width:{max(pct(e["t"][1]) - pct(e["t"][0]), .6):.2f}%" title="{escape(e["message"])}"></div>'
                            for e in s["errors"] if who and e.get("who") == who and e.get("t"))
            return f'<div class="row"><div>{escape(label)}</div><div class="track">{"".join(bars)}{zones}</div></div>'

        bad_at = {e["at"] for e in s["errors"]}
        bad = lambda at, cls: "bad" if at in bad_at else cls
        out.append(f'<h2>{escape(s["id"])}: {escape(s.get("summary", ""))} ({D:g}s)</h2><div class="wrap"><div class="g">')
        out.append('<div class="row"><div></div><div class="ruler">' + "".join(f'<span style="left:{pct(i):.2f}%">{i}</span>' for i in range(int(D) + 1)) + "</div></div>")
        cams = s["camera"]
        out.append(lane("ক্যামেরা", [bar(bad(f"camera[{i}]", "cam"), c["t"], cams[i + 1]["t"] if i + 1 < len(cams) else D, f'{c.get("shot")} {c.get("target", "")}') for i, c in enumerate(cams)]))
        for aid in s["actors"]:
            out.append(lane(aid, [bar(bad(x["at"], "act"), *x["t"], x["do"]) for x in s["spans"] if x["who"] == aid and not x["do"].startswith("effect:")], aid))
        if s["effects"]:
            out.append(lane("ইফেক্ট", [bar(bad(f"effects[{i}]", "fx"), *f["t"], f'{f["effect"]} → {f["on"]}') for i, f in enumerate(s["effects"])]))
        out.append(lane("অডিও", [bar(bad(f"dialogue[{i}]", "aud"), t["t0"], t["t1"], f'{t["actor"]}: {" ".join(t["words"])}') for i, t in enumerate(s["talk"])]))
        out.append("</div></div>")
        if s["errors"]:
            out.append("<ul>" + "".join(f'<li>{escape(e["at"])}: {escape(e["message"])}</li>' for e in s["errors"]) + "</ul>")
        else:
            out.append("<p>কোনো ভুল নেই</p>")
    return "".join(out) + "</html>"

def build(p):
    report, shots = p.validate(), []
    for row in p.story()["shots"]:
        shot, res = p.shot(row["id"]) or {}, p.compile(row["id"])
        ok = lambda rows, key: [r for r in rows or [] if isinstance(r, dict) and isinstance(r.get(key), (int, float, list))]
        shots.append({"id": row["id"], "summary": row.get("summary", ""), "duration": res["duration"], "spans": res["spans"], "talk": res["talk"],
                      "camera": ok(shot.get("camera"), "t"), "effects": ok(shot.get("effects"), "t"),
                      "actors": [a.get("id", "?") for a in shot.get("actors") or []], "errors": report[row["id"]]})
    out = p.path("timeline.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page(p.story().get("title", "টাইমলাইন"), shots))
    return out
