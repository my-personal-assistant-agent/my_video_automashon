"""কোডে আঁকা (puppet) চরিত্র → এক ফাইলের SVG (view_front/side/back + মুখ-চোখ) → assets/pending/characters/।
পরের ভিডিওতে একই নামে একই চেহারা; মালিক assets/characters/-এ সরালে স্থায়ী।"""
import io, os, base64, tempfile
from xml.sax.saxutils import quoteattr
from PIL import Image
import puppet
from behaviors import registry

def _image(im):
    box = im.getbbox()
    data = io.BytesIO()
    im.crop(box).save(data, "PNG")
    return (f'<image x="{box[0]}" y="{box[1]}" width="{box[2] - box[0]}" height="{box[3] - box[1]}" '
            f'href="data:image/png;base64,{base64.b64encode(data.getvalue()).decode()}"/>')

def _dot(x, y):
    return f'<circle cx="{x}" cy="{y}" r="2" fill="#000" fill-opacity="0.02"/>'

def character_svg(look, voice, seed, name):
    st = puppet.style(look, voice, seed)
    skin = "#%02x%02x%02x" % st["skin"]
    views = []
    for view in ("front", "side", "back"):
        parts, eyes, mouth = puppet.draw(st, view)
        groups = []
        for part, (art, joint, parent, z) in parts.items():
            parent = parent if parent == "root" else f"{view}_{parent}"
            groups.append(f'<g id="{view}_{part}" data-parent="{parent}" data-pivot="{joint[0]},{joint[1]}" data-z="{z}">'
                          f'{_image(art.im.resize((puppet.W, puppet.H), Image.LANCZOS))}</g>')
        if eyes and mouth:
            x, y = mouth
            shut = "".join(f'<ellipse cx="{a}" cy="{b}" rx="20" ry="22" fill="{skin}"/><path d="M{a - 18} {b} H{a + 18}" stroke="#2b1c18" stroke-width="6"/>' for a, b in eyes)
            face = {"eyes_open": "".join(_dot(a, b) for a, b in eyes), "eyes_closed": shut, "mouth_closed": _dot(x, y),
                    "mouth_a": f'<ellipse cx="{x}" cy="{y}" rx="24" ry="18" fill="#46122a"/>',
                    "mouth_o": f'<ellipse cx="{x}" cy="{y}" rx="13" ry="15" fill="#46122a"/>',
                    "mouth_e": f'<ellipse cx="{x}" cy="{y}" rx="26" ry="9" fill="#46122a"/>'}
            groups += [f'<g id="{view}_{k}">{v}</g>' for k, v in face.items()]
        views.append(f'<g id="view_{view}">{"".join(groups)}</g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 1000" width="600" height="1000" data-name={quoteattr(name)} '
            f'data-voice={quoteattr(voice)} data-look={quoteattr(look)}>{"".join(views)}</svg>')

def save_character(look, voice, ident, name):
    """ফল: স্থানীয় SVG পথ"""
    stem = "".join(c for c in ident.lower() if c.isascii() and (c.isalnum() or c == "_"))[:40] or "character"
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, stem + ".svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(character_svg(look, voice, ident, name or ident))
        return registry.publish(path, "characters", stem + ".svg")
