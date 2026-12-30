/* PixiJS (v8) মঞ্চ: load(spec) একবার, তারপর frame(k) প্রতি ফ্রেমে JPEG (data URL) ফেরত দেয়। সব নড়াচড়া k থেকে হিসাব, তাই ফল প্রতিবার এক। */
(() => {
  const { w: W, h: H } = window.FRAME || { w: 1080, h: 1920 }, FPS = 30, ANIM = 12, WIDE = W > H;
  const ANGLE_K = { wide: .8, medium: 1, close: 1.25 }, COUNT_K = { 1: 1, 2: .9, 3: .78 };
  const GROUND = { wide: .78, medium: .82, close: .9 }, PUSH = { wide: 0, medium: .12, close: .3 };
  const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
  const ease = x => .5 - .5 * Math.cos(Math.PI * clamp(x, 0, 1));
  let app, S, world, bg, actors = [], props = [], fx, fxItems = [], caption, bubble, veil, TL = null, objects = [], performanceTime = 0, camNow = [0, 0, 0];
  let FX = null, shown = [], grabs = [];
  let scenery = [], front = null, lamps = null;

  const rand = seed => () => (seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296;

  async function sheet([png, json]) {
    const texture = await PIXI.Assets.load(png);
    const data = await (await fetch(json)).json();
    const s = new PIXI.Spritesheet(texture, data);
    await s.parse();
    return s.textures;
  }

  function sprite(tex, px, py) {
    const s = new PIXI.Sprite(tex);
    s.anchor.set(px / tex.width, py / tex.height);
    return s;
  }

  // ---------------- নড়াচড়া করা SVG প্রপ ----------------
  async function liveProp(p) {
    const { w, h, layers } = p.live, node = new PIXI.Container(), inner = new PIXI.Container(), moving = [];
    node.addChild(inner);
    for (const L of layers) {
      const img = new Image();
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(L.svg);
      await img.decode();
      const s = new PIXI.Sprite(PIXI.Texture.from(img));
      s.width = w; s.height = h;
      const base = { x: s.scale.x, y: s.scale.y };
      s.pivot.set(L.px / base.x, L.py / base.y);          // জোড়ার বিন্দু ঘিরে ঘোরা/বড় হওয়া
      s.position.set(L.px - w / 2, L.py - h);
      s.tint = S.tint;
      inner.addChild(s);
      moving.push({ s, L, base, y: L.py - h });
    }
    return { node, inner, moving, h };
  }

  function animateProp(p, t) {
    const grown = (delay, dur) => ease(clamp((t - delay) / dur, 0, 1));
    for (const { s, L, base, y } of p.moving) {
      let k = 1, rot = 0, dy = 0, alpha = 1;
      const speed = L.speed ?? 1.8, wave = Math.sin(t * speed + (L.phase ?? 0));
      for (const a of L.anim) {
        if (a === "sway") rot += (L.amp ?? 3) * Math.PI / 180 * wave;
        if (a === "bob") dy += (L.amp ?? 8) * wave;
        if (a === "pulse") k *= 1 + (L.amp ?? .04) * wave;
        if (a === "spin") rot += t * speed;
        if (a === "grow") k *= Math.max(.001, grown(L.delay ?? 0, L.dur ?? 2));
        if (a === "blink") alpha = .55 + .45 * wave;
        if (a === "fall") {
          const q = (t * speed * .25 + (L.phase ?? 0)) % 1;
          dy += q * (L.amp ?? 250); rot += Math.sin(q * 12) * .5; alpha = q > .85 ? (1 - q) / .15 : 1;
        }
      }
      s.scale.set(base.x * k, base.y * k);
      s.rotation = rot; s.y = y + dy; s.alpha = alpha;
    }
    // গল্পে পুরো প্রপের জন্য বলা হলে: {"anim": "grow"} বা "sway"
    p.inner.scale.set(p.anim.includes("grow") ? .25 + .75 * grown(0, 3) : 1);
    p.inner.rotation = p.anim.includes("sway") ? .03 * Math.sin(t * 1.6) : 0;
  }

  // HF-এর তোলা-যায় প্রপ (SVG) → বস্তু; উৎস = তলার মাঝখান, ১০০০ একক = চরিত্রের উচ্চতা
  async function svgArt(def) {
    const img = new Image();
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(def.svg);
    await img.decode();
    const back = new PIXI.Container(), s = new PIXI.Sprite(PIXI.Texture.from(img));
    s.width = def.size[0] * 1000; s.height = def.size[1] * 1000;
    s.position.set(-def.size[0] * 500, -def.size[1] * 1000);
    back.addChild(s);
    return { back, front: new PIXI.Container() };
  }

  // built-in action: চরিত্রের নিজের অংশ দেখানো/লুকানো/ঘোরানো/সরানো; প্রতি ফ্রেমে শুধু t থেকে
  function ownParts(a, t) {
    for (const [name, q] of Object.entries(V22.prims.parts(S.timeline.ops || [], a.id, t))) {
      const node = a.nodes[name], part = a.rig.parts.find(p => p.name === name);
      if (!node || !part) continue;
      node.visible = q.show ?? !(a.rig.hidden || []).includes(name);
      if (q.angle !== null || !/^(torso|head|uarm|farm|hand|thigh|shin|foot)/.test(name)) node.rotation = q.angle || 0;
      if (!/^(torso|head|thigh|shin)/.test(name)) {
        node.scale.set(q.size);
        node.position.set(part.at[0] + q.x * a.rig.height, part.at[1] + q.y * a.rig.height);
      }
    }
  }

  let talkCaps = [];
  async function load(spec) {
    S = spec;
    talkCaps = [];
    try {
      const face = new FontFace("bn", "url(/font.ttf)");
      document.fonts.add(await face.load());
    } catch (e) { /* সিস্টেম ফন্ট */ }
    app = new PIXI.Application();
    await app.init({ width: W, height: H, background: 0x000000, antialias: true, autoStart: false,
                     preference: "webgl", preserveDrawingBuffer: true });
    document.body.appendChild(app.canvas);

    world = new PIXI.Container();
    app.stage.addChild(world);
    bg = new PIXI.Sprite(await PIXI.Assets.load(S.bg));
    bg.tint = S.tint;
    world.addChild(bg);
    lamps = new PIXI.Container();                        // রাতের আলো: ব্যাকগ্রাউন্ডের রং-বদল এতে পড়ে না
    world.addChild(lamps);
    const layer = new PIXI.Container();
    layer.sortableChildren = true;
    world.addChild(layer);
    front = new PIXI.Container();                        // পরিবেশের যে অংশ চরিত্রের সামনে
    world.addChild(front);
    scenery = [];
    for (const L of S.scenery || []) {
      const s = new PIXI.Sprite(await PIXI.Assets.load(L.png));
      s.pivot.set(L.px - L.x, L.py - L.y);
      s.position.set(L.px, L.py);
      if (L.front) s.tint = S.tint;                      // bg-র সন্তান রং এমনিতেই পায়
      (L.front ? front : L.when === "night" ? lamps : bg).addChild(s);
      s.visible = !L.when || (L.when === "night") === !!S.night;
      scenery.push({ s, L, near: 0 });
    }

    for (const p of S.props) {
      if (p.live) {
        const art = await liveProp(p);
        layer.addChild(art.node);
        props.push({ ...p, ...art });
        continue;
      }
      const tex = (await sheet(p.sheet))[p.frame];
      const node = sprite(tex, tex.width / 2, tex.height);
      node.tint = S.tint;
      layer.addChild(node);
      props.push({ ...p, node, h: tex.height });
    }
    if (S.timeline) {
      TL = V22.timeline(S.timeline);
      for (const o of S.timeline.objects) {
        const def = S.timeline.types[o.type], art = def.svg ? await svgArt(def) : V22.art(o.type, def.size);
        art.back.tint = S.tint;
        layer.addChild(art.back);
        if (art.front && art.front.children.length) { art.front.tint = S.tint; layer.addChild(art.front); }
        objects.push({ ...o, def, art });
      }
    }
    if (TL) {
      FX = V22.fx();
      FX.marks.zIndex = V22.depth(S.ground + .012, 1);          // ঝালাইয়ের বস্তুর ওপরে
      layer.addChild(FX.marks);
      world.addChild(FX.top);
    }
    for (const a of S.actors) {
      const tex = await sheet(a.sheet), shadow = new PIXI.Graphics(), views = {};
      const make = R => {
        const root = new PIXI.Container(), nodes = { root };
        root.sortableChildren = true;
        for (const p of R.parts) {                       // অভিভাবক আগে আসে
          const node = new PIXI.Container(), img = sprite(tex[p.frame], ...p.pivot);
          node.sortableChildren = true;
          img.tint = S.tint;
          node.addChild(img);
          node.position.set(...p.at);
          node.zIndex = p.z;
          nodes[p.parent].addChild(node);
          nodes[p.name] = node;
          if ((R.hidden || []).includes(p.name)) node.visible = false;      // built-in action না চললে লুকানো
          if (/^(mouth|eyes)_/.test(p.name)) node.visible = p.name === "mouth_closed" || p.name === "eyes_open";
        }
        let mouth = null;
        if (R.mouth) {
          mouth = new PIXI.Graphics().ellipse(0, 0, 1, 1).fill(0x46122a);
          mouth.position.set(...R.mouth);
          mouth.zIndex = 1;
          nodes.head.addChild(mouth);
        }
        const lids = (R.eyes || []).map(([x, y, r]) => {
          const g = new PIXI.Graphics().ellipse(0, 0, r * 1.15, r).fill(R.skin)
            .moveTo(-r, r * .1).lineTo(r, r * .1).stroke({ width: Math.max(2, r * .22), color: 0x2a1a14 });
          g.position.set(x, y);
          g.tint = S.tint;
          g.zIndex = 1;
          nodes.head.addChild(g);
          return g;
        });
return { rig: R, root, nodes, mouth, lids };
      };
      views.front = make(a.rig);
      for (const [name, R] of Object.entries(S.timeline ? a.views || {} : {})) views[name] = make(R);
      shadow.ellipse(0, 0, 1, 1).fill({ color: 0x000000, alpha: .3 });
      layer.addChild(shadow);
      for (const v of Object.values(views)) { layer.addChild(v.root); v.root.visible = v === views.front; }
      actors.push({ ...a, ...views.front, views, shadow });
    }

    fx = new PIXI.Container();
    app.stage.addChild(fx);
    makeEffect();
    caption = makeCaption();
    app.stage.addChild(caption);
    for (const d of S.explicit ? S.talk : []) {       // explicit: সংলাপ যখন, ক্যাপশন তখন
      const box = makeCaption(d.words);
      app.stage.addChild(box);
      talkCaps.push({ box, d });
    }
    bubble = makeBubble();
    app.stage.addChild(bubble.box);
    veil = new PIXI.Graphics().rect(0, 0, W, H).fill(S.transition === "flash" ? 0xffffff : 0x000000);
    app.stage.addChild(veil);
    await document.fonts.ready;
    return true;
  }

  function makeEffect() {
    const r = rand(S.seed + 11), kind = S.effect;
    if (kind === "vignette") {
      for (let i = 0; i < 14; i++) {
        const g = new PIXI.Graphics().rect(i * 9, i * 9, W - i * 18, H - i * 18).stroke({ width: 18, color: 0x000000, alpha: .28 * (1 - i / 14) });
        fx.addChild(g);
      }
      return;
    }
    if (kind === "none") return;
    for (let i = 0; i < 36; i++) {
      const g = new PIXI.Graphics();
      if (kind === "rain") g.rect(0, 0, 3, 46).fill({ color: 0xbfd8ff, alpha: .6 });
      else if (kind === "hearts") g.circle(-9, 0, 11).circle(9, 0, 11).poly([-19, 4, 19, 4, 0, 26]).fill({ color: 0xff5c8a, alpha: .85 });
      else if (kind === "speed_lines") g.rect(0, 0, 220, 4).fill({ color: 0xffffff, alpha: .5 });
      else g.star(0, 0, 4, 16, 5).fill({ color: 0xfff1a8, alpha: .9 });
      fx.addChild(g);
      fxItems.push({ g, x: r() * W, y: r() * H, v: .5 + r(), p: r() * 6.28 });
    }
  }

  function moveEffect(t) {
    for (const f of fxItems) {
      let x = f.x, y = f.y;
      if (S.effect === "rain") y = (f.y + t * 1500 * f.v) % H;
      else if (S.effect === "hearts") y = ((f.y - t * 190 * f.v) % H + H) % H;
      else if (S.effect === "speed_lines") x = (f.x + t * 2200 * f.v) % (W + 220) - 220;
      else f.g.alpha = .35 + .65 * Math.abs(Math.sin(t * 3 + f.p));
      f.g.position.set(x, y);
    }
  }

  function makeCaption(words = S.words) {
    const box = new PIXI.Container(), style = { fontFamily: "bn, sans-serif", fontSize: WIDE ? 52 : 64, padding: 12 };
    const space = 18, max = WIDE ? 1500 : 860, line = WIDE ? 76 : 108;
    const rows = [[]];
    let used = 0;
    for (const w of words) {
      const hot = S.emphasis.some(e => e && w.includes(e));
      const t = new PIXI.Text({ text: w, style: { ...style, fill: hot ? 0xffd60a : 0xffffff } });
      if (used && used + space + t.width > max) { rows.push([]); used = 0; }
      used += (used ? space : 0) + t.width;
      rows[rows.length - 1].push(t);
    }
    const widths = rows.map(r => r.reduce((n, t) => n + t.width, 0) + space * (r.length - 1));
    const bw = Math.max(...widths) + 90, bh = rows.length * line + 40, top = (WIDE ? H - 28 : H - 160) - bh;              // চওড়া ফ্রেমে একদম নিচে, পা ঢাকে না
    box.addChild(new PIXI.Graphics().roundRect((W - bw) / 2, top, bw, bh, 36).fill({ color: 0x0a0a14, alpha: .75 }));
    rows.forEach((row, i) => {
      let x = (W - widths[i]) / 2;
      for (const t of row) {
        t.anchor.set(0, .5);
        t.position.set(x, top + 20 + line * (i + .5));
        box.addChild(t);
        x += t.width + space;
      }
    });
    return box;
  }

  function makeBubble() {
    const box = new PIXI.Container();
    const bg = new PIXI.Graphics();
    const text = new PIXI.Text({ text: "", style: { fontFamily: "bn, sans-serif", fontSize: 46, fill: 0x161616,
      align: "center", wordWrap: true, wordWrapWidth: 430, padding: 8 } });
    text.anchor.set(.5);
    box.addChild(bg, text);
    box.visible = false;
    return { box, bg, text };
  }

  function updateBubble() {
    if (!bubble || !S.bubble || !S.bubble.text) { if (bubble) bubble.box.visible = false; return; }
    const target = actors.find(a => a.id === S.bubble.actor) || actors[0];
    if (!target || !target.root.visible) { bubble.box.visible = false; return; }
    bubble.text.text = S.bubble.text;
    const w = Math.min(610, Math.max(260, bubble.text.width + 70)), h = Math.max(112, bubble.text.height + 46);
    bubble.bg.clear().roundRect(-w / 2, -h, w, h, 30).fill({ color: 0xffffff, alpha: .96 })
      .poly([-32, -8, 0, 24, 32, -8]).fill({ color: 0xffffff, alpha: .96 });
    bubble.text.position.set(0, -h / 2 - 2);
    const x = clamp(target.root.x, w / 2 + 18, W - w / 2 - 18);
    const y = clamp(target.root.y - (target.screen?.h || 500) * .72, h + 28, H - 260);
    bubble.box.position.set(x, y);
    bubble.box.visible = true;
  }

  // প্রতিটি জোড়ার কোণ (রেডিয়ান)। d = +1 ছবির বাঁ দিকের অঙ্গ, -1 ডান দিকের; ধনাত্মক d*কোণ = বাইরের দিকে ওঠা
  function limbs(a, tq, say, walk) {
    const out = {}, speaking = a.speaking, g = speaking ? S.gesture : "none", active = a.x < .5 ? "r" : "l";
    const up = ease(tq / .45);
    for (const side of ["l", "r"]) {
      const d = side === "l" ? 1 : -1, ph = a.phase + (side === "l" ? 0 : 1.9), mine = side === active;
      let u = .025 * Math.sin(tq * 1.7 + ph), f = .03 * Math.sin(tq * 2.1 + ph), h = .04 * Math.sin(tq * 2.6 + ph);
      if (speaking && mine) { u += say * .22; f += say * (.55 + .25 * Math.sin(tq * 9)); h += say * .2 * Math.sin(tq * 11); }
      if (a.emotion === "sad" || a.emotion === "tender") { u -= .08; f -= .05; }
      if (a.emotion === "angry" && mine) { u += .5 * up; f += (1.5 + .2 * Math.sin(tq * 20)) * up; }
      if (a.emotion === "excited" || a.emotion === "funny") { u += (.45 + .15 * Math.sin(tq * 8 + ph)) * up; f += .7 * up; }
      if (a.emotion === "surprised" || a.emotion === "scared") { u += .55 * up; f += .9 * up; }
      if (g === "wave" && mine) { u = 1.9 * up; f = (.7 + .45 * Math.sin(tq * 11)) * up; h = .2 * Math.sin(tq * 11); }
      if (g === "point" && mine) { u = 1.35 * up; f = .1 * up; h = 0; }
      if (g === "raise_hands") { u = 2.3 * up; f = (.45 + .15 * Math.sin(tq * 9)) * up; }
      if (g === "shrug") { u = .35 * up; f = 1.15 * up; h = .4 * up; }
      out["uarm_" + side] = d * (u + d * .12 * Math.sin(tq * 9) * walk);
      out["farm_" + side] = d * f;
      out["hand_" + side] = d * h;
      const step = Math.sin(tq * 9 + (side === "l" ? 0 : Math.PI));
      out["thigh_" + side] = .2 * step * walk;
      out["shin_" + side] = -d * .28 * Math.max(0, step) * walk;
      out["foot_" + side] = d * .12 * Math.max(0, step) * walk;
    }
    out.skirt = .035 * Math.sin(tq * 9) * walk + .008 * Math.sin(tq * 1.4 + a.phase);
    return out;
  }

  // ---------------- v22: world, বস্তু ও ক্যামেরা ----------------
  function focusOf(target, t) {
    const a = S.timeline.actors.find(x => x.id === target);
    if (a) return TL.actor(a.id, t);
    const o = S.timeline.objects.find(x => x.id === target);
    return o ? TL.object(o, t) : { u: .5, v: S.ground };
  }
  function stageCamera(t) {
    const cam = V22.camera(S.timeline.camera, t, S.timeline.presets, focusOf,
      { fit: W / bg.texture.width * Math.max(1, H / (bg.texture.height * W / bg.texture.width)), tex: bg.texture, ground: S.ground, person: S.person });
    bg.scale.set(cam.scale);
    bg.position.set(cam.tx, cam.ty);
    return cam;
  }
  // বস্তুর বিন্দু → পর্দার স্থানাঙ্ক (টেবিলের ওপরের জিনিস lift পরিমাণ ওপরে)
  function pointOn(o, name, t, tx, ty, person) {
    const st = TL.object(o, t), unit = person * V22.world.depthScale(st.v, S.ground), p = o.def.points[name] || [0, -o.def.size[1] / 2];
    return [tx + st.u * bg.width + p[0] * (name === "top" ? o.side || 1 : 1) * unit, ty + st.v * bg.height + (p[1] - st.lift) * unit];
  }
  // পাশ থেকে হাঁটা: মাটিতে থাকা পা শরীরের সমান গতিতে পেছনে যায়, তাই পিছলায় না
  function gait(R, dist, w) {
    const shin = V22.rig.at(R, "shin_r"), foot = V22.rig.at(R, "foot_r"), L = shin[1] + foot[1], step = L * .8;
    const n = dist / step, out = { drop: 0 };
    for (const side of ["l", "r"]) {
      const c = (n + (side === "r" ? 0 : 1)) % 2, stance = c < 1, f = stance ? c : c - 1;
      const x = stance ? step * (.5 - f) : step * (V22.ease(f) - .5);
      const th = Math.asin(V22.clamp(x / L, -.9, .9)) * w, knee = stance ? 0 : .9 * Math.sin(Math.PI * f) * w;
      out["thigh_" + side] = -th;
      out["shin_" + side] = knee;
      out["foot_" + side] = stance ? th : th * .5 - knee * .5;
      out["uarm_" + side] = th * .9;                                   // বিপরীত হাত সামনে
      out["farm_" + side] = -.35 * w;
      out["hand_" + side] = 0;
      if (stance) { out.drop = L * (1 - Math.cos(th)); out.stance = side; out.step = Math.floor(n); }
    }
    return out;
  }
  function pose(a, st, angles, s, x, y) {
    const R = a.rig, N = a.nodes, sit = st.sit;
    const side = a.viewName === "side";
    const flip = side ? st.facing === "left" : a.rig.facing !== "front" && st.walk > 0 && st.facing ? (R.facing === "left") === (st.facing === "right") : a.flip;
    const turned = S.explicit && !side && R.facing !== "front" && st.facing ? (R.facing === "left") === (st.facing === "right") : flip;
    a.root.scale.set(turned ? -s : s, s);
    // বসা: শরীর আসনে নামে, সামনে থেকে উরু খাটো দেখায়
    let drop = 0;
    const thigh = V22.rig.at(R, "thigh_l"), shin = V22.rig.at(R, "shin_l");
    const k = 1 - (1 - S.timeline.poses.sit.thigh_scale) * sit;
    if (thigh && shin) drop = shin[1] * (1 - k) * s;
    else if (R.skirt) drop = R.height * .12 * sit * s;
    a.root.y = y + drop;
    for (const d of ["l", "r"]) {
      if (N["thigh_" + d]) N["thigh_" + d].scale.y = k;
      if (N["shin_" + d]) N["shin_" + d].scale.y = 1 / k;
    }
    if (N.skirt) N.skirt.scale.y = 1 - .3 * sit;
    if (N.torso) N.torso.y = R.parts.find(p => p.name === "torso").at[1];
    if (R.kind === "quadruped" && st.walk > 0)
      ["leg_fl", "leg_br", "leg_fr", "leg_bl"].forEach((n, i) => angles[n] = .35 * Math.sin(performanceTime * 10 + (i < 2 ? 0 : Math.PI)) * st.walk);
    a.gait = null;
    if (R.kind === "bird" && st.walk > 0) {
      for (const [n, sign] of [["leg_l", 1], ["leg_r", -1], ["wing_l", 1], ["wing_r", -1]])
        if (N[n]) angles[n] = sign * .4 * Math.sin(performanceTime * 10) * st.walk;
    }
    if (!R.limbs) return;
    if (side && st.walk > 0 && V22.rig.at(R, "shin_r")) {
      const g = gait(R, st.dist * bg.width / s, Math.min(1, st.walk));
      for (const k of Object.keys(g)) if (N[k]) angles[k] = g[k];
      a.root.y = y + g.drop * s + Math.abs(Math.sin(performanceTime * 9)) * .03 * st.walk * a.rig.height * s;   // ওপরের হপ বাতিল
      a.gait = g;
    } else if (st.walk > 0) {                          // সামনে/পেছনে হাঁটা: পা পালা করে ওঠে
      for (const [d, sign] of [["l", 1], ["r", -1]]) {
        const lift = Math.max(0, sign * Math.sin(performanceTime * 8)) * st.walk;
        for (const k of ["thigh_", "shin_", "foot_"]) if (N[k + d]) angles[k + d] = 0;
        if (N["thigh_" + d]) N["thigh_" + d].scale.y = 1 - .14 * lift;
      }
    }
    const blend = (name, v, w) => { angles[name] = (angles[name] || 0) * (1 - w) + v * w; };
    if (st.hold && V22.rig.has(R, st.hold.arm)) {
      const out = side ? -1 : st.hold.arm === "l" ? 1 : -1;       // পাশ থেকে দুই হাতই সামনে ভাঁজ হয়
      blend("uarm_" + st.hold.arm, out * S.timeline.poses.hold.uarm, 1);
      blend("farm_" + st.hold.arm, out * S.timeline.poses.hold.farm, 1);
    }
    if (st.gesture && V22.rig.has(R, st.gesture.arm)) {
      const out = st.gesture.arm === "l" ? 1 : -1, g = st.gesture;
      blend("uarm_" + g.arm, out * g.pose.uarm, g.w);
      blend("farm_" + g.arm, out * (g.pose.farm + (g.wave ? .45 * Math.sin(performanceTime * 11) : 0)), g.w);
    }
    if (st.reach && V22.rig.has(R, st.reach.arm)) {
      const o = objects.find(q => q.id === st.reach.object), d = st.reach.arm;
      if (!o) return;
      const p = pointOn(o, st.reach.point, performanceTime, ...camNow);
      const local = [(p[0] - a.root.x) / (turned ? -s : s) + st.reach.shake * 8, (p[1] - a.root.y) / s];
      const ik = V22.rig.reach(R, d, local);
      blend("uarm_" + d, ik.uarm, st.reach.w);
      blend("farm_" + d, ik.farm, st.reach.w);
      blend("hand_" + d, 0, st.reach.w);
      a.reach = { target: p, w: st.reach.w, arm: d };
    }
  }
  function drawObjects(t, tx, ty, person) {
    for (const o of objects) {
      const st = TL.object(o, t), def = o.def;
      let x = tx + st.u * bg.width, y = ty + st.v * bg.height, unit = person * V22.world.depthScale(st.v, S.ground), lift = st.lift, turn = 1;
      o.art.back.visible = !st.hidden;
      if (st.hidden) continue;
      let z = V22.depth(st.v, def.pickable ? 3 : o.type === "chair" ? -2 : 0);
      const holder = st.holder && actors.find(a => a.id === st.holder);
      if (holder && V22.rig.has(holder.rig, st.arm)) {
        const ang = {};
        for (const n of ["uarm_", "farm_"]) ang[n + st.arm] = holder.nodes[n + st.arm].rotation;
        const w = V22.rig.wrist(holder.rig, st.arm, ang), r = holder.root;
        x = r.x + w[0] * r.scale.x; y = r.y + w[1] * r.scale.y + def.size[1] * unit * .5; lift = 0;
        if (def.tool) { turn = holder.dir || 1; unit = toolUnit(holder); y = r.y + w[1] * r.scale.y; }
        z = r.zIndex + 2;
      }
      o.art.back.position.set(x, y - lift * unit);
      o.art.back.scale.set(turn * unit / 1000, unit / 1000);
      o.art.back.zIndex = z;
      o.art.back.visible = !(holder && holder.root.alpha < .5);
      if (o.art.update) {                              // কবজায় ঘোরা
        o.art.update(st.open);
        o.art.front.position.copyFrom(o.art.back.position);
        o.art.front.scale.copyFrom(o.art.back.scale);
        o.art.front.zIndex = z + 2;
        o.screen = { x, y, unit };
      }
    }
  }

  // ---------------- রেসিপির ধাপ ও ইফেক্ট ----------------
  const toolUnit = a => camNow[2] * V22.world.depthScale(a.state.v, S.ground);
  const anglesOf = a => Object.fromEntries(a.rig.parts.map(p => [p.name, a.nodes[p.name].rotation]));
  const screenOf = (a, local) => [a.root.x + local[0] * a.root.scale.x, a.root.y + local[1] * a.root.scale.y];
  function toolOffset(use, who) {                      // হাতিয়ারের grip → tip (পর্দার পিক্সেলে)
    const a = actors.find(q => q.id === who), o = objects.find(q => q.id === use.o), unit = toolUnit(a);
    const g = o.def.points.grip, p = o.def.points[use.p];
    return [(p[0] - g[0]) * unit * (a.dir || 1), (p[1] - g[1]) * unit];
  }
  function resolve(ref, t) {
    if (ref.a) {
      const a = actors.find(q => q.id === ref.a);
      const toward = ref.p === "hem" ? Math.sign((actors.find(q => q !== a)?.root.x ?? 0) - a.root.x) || 1 : 1;
      return screenOf(a, V22.rig.point(a.rig, ref.p, anglesOf(a), toward * Math.sign(a.root.scale.x)));
    }
    const o = objects.find(q => q.id === ref.o);
    const holder = actors.find(a => a.id === TL.object(o, t).holder);
    if (holder && o.def.tool) {                        // হাতে থাকা হাতিয়ারের বিন্দু = কবজি + দূরত্ব
      const arm = TL.object(o, t).arm, w = screenOf(holder, V22.rig.wrist(holder.rig, arm, anglesOf(holder))), d = toolOffset({ o: o.id, p: ref.p }, holder.id);
      return [w[0] + d[0], w[1] + d[1]];
    }
    return pointOn(o, ref.p, t, ...camNow);
  }
  function runPrims(t) {
    const ops = S.timeline.ops || [], P = V22.prims;
    grabs = [];
    const order = [...actors].sort((a, b) => (a.rig.kind === "quadruped") - (b.rig.kind === "quadruped"));   // মানুষ আগে: প্রাণী তার কাপড় ধরে
    for (const a of order) {
      if (!a.state || !ops.some(o => o.who === a.id)) continue;
      const N = a.nodes, quad = a.rig.kind === "quadruped";
      a.dir = P.dir(ops, a.id, t);
      if (a.dir && a.rig.facing !== "front" && !(a.state.walk > 0))
        a.root.scale.x = Math.abs(a.root.scale.x) * a.dir * (a.rig.facing === "left" ? -1 : 1);
      const posed = anglesOf(a);
      P.pose(ops, a.id, t, posed);
      for (const [n, v] of Object.entries(posed)) if (N[n]) N[n].rotation = v;
      const off = P.offset(ops, a.id, t);
      a.root.x += off[0] * a.screen.h / a.tall; a.root.y += off[1] * a.screen.h / a.tall;
      a.lift = off[1] * a.screen.h / a.tall;
      if (ops.some(o => o.who === a.id && o.kind === "move" && t >= o.t0 && t <= o.end)) a.root.rotation = 0;
      const shift = off[0] * a.screen.h / a.tall;
      ownParts(a, t);
      const limbPoint = limb => limb === "mouth" ? "mouth" : limb;
      const rest = limb => screenOf(a, V22.rig.point(a.rig, limbPoint(limb), anglesOf(a)));
      const targets = P.targets(ops, a.id, t, rest, { resolve, offset: toolOffset });
      for (const [limb, q] of Object.entries(targets)) {
        if (quad && limb === "mouth") {                // ঘাড় ঘুরিয়ে উচ্চতা, শরীর সরিয়ে দূরত্ব মেলানো
          const zero = { ...anglesOf(a), neck: 0, head: 0 };
          const J = V22.rig.point(a.rig, "neck", zero), M = V22.rig.point(a.rig, "mouth", zero);
          const r = Math.hypot(M[0] - J[0], M[1] - J[1]), a0 = Math.atan2(M[1] - J[1], M[0] - J[0]);
          const want = (q.pos[1] - a.root.y) / a.root.scale.y - J[1];
          const turn = V22.clamp(Math.asin(V22.clamp(want / r, -1, 1)) - a0, -1.4, 1.4) * q.w;
          N.neck.rotation = turn; N.head.rotation = 0;
          const nx = V22.rig.point(a.rig, "mouth", anglesOf(a))[0];
          a.root.x += (q.pos[0] - nx * a.root.scale.x - (a.root.x - shift)) * q.w;
        } else if (limb.startsWith("hand_")) {
          const side = limb.slice(-1);
          if (!V22.rig.has(a.rig, side)) continue;
          const local = [(q.pos[0] - a.root.x) / a.root.scale.x, (q.pos[1] - a.root.y) / a.root.scale.y];
          const ik = V22.rig.reach(a.rig, side, local);
          N["uarm_" + side].rotation = ik.uarm; N["farm_" + side].rotation = ik.farm;
          if (N["hand_" + side]) N["hand_" + side].rotation = 0;
        }
      }
      for (const at of P.attached(ops, a.id, t)) {
        const goal = resolve(at.to, t), tip = resolve({ a: a.id, p: at.limb }, t);
        grabs.push({ who: a.id, goal, tip, error: Math.hypot(tip[0] - shift - goal[0], tip[1] - goal[1]) / a.screen.h });
      }
      a.shadow.position.x = a.root.x;
    }
  }
  function faces(a, t, say, blink) {
    const N = a.nodes, forced = TL ? V22.prims.face(S.timeline.ops || [], a.id, t) : [];
    const pick = (prefix, fallback) => {
      const name = forced.filter(f => f.startsWith(prefix)).pop() || fallback;
      const have = Object.keys(N).filter(n => n.startsWith(prefix));
      for (const n of have) N[n].visible = n === (N[name] ? name : have.find(x => x === "eyes_open" || x === "mouth_closed"));
    };
    pick("mouth_", say > .08 ? ["mouth_a", "mouth_o", "mouth_e"][say > .6 ? 0 : 1 + Math.floor(t * 8) % 2] : "mouth_closed");
    pick("eyes_", blink ? "eyes_closed" : a.emotion === "angry" ? "eyes_angry" : a.emotion === "surprised" || a.emotion === "scared" ? "eyes_shock" : a.emotion === "happy" || a.emotion === "funny" ? "eyes_happy" : "eyes_open");
  }
  function drawEffects(t, tx, ty, person) {
    shown = [];
    if (!FX) return;
    FX.begin();
    const bgPoint = q => {
      const unit = person * V22.world.depthScale(q[1], S.ground);
      return [tx + q[0] * bg.width, ty + q[1] * bg.height + q[2] * unit];
    };
    const unit = person * V22.world.depthScale(S.ground, S.ground);
    for (const o of objects) o.art.back.tint = S.tint;
    for (const m of S.timeline.marks || []) FX.mark(bgPoint(m.from), bgPoint(m.to), unit);
    for (const g of grabs) FX.cloth(g.goal, g.tip, unit, 0x3d5c9e);
    (S.timeline.ops || []).forEach((o, i) => {
      if (t < o.t0) return;
      if (o.kind === "link" && t < o.t1) FX.link(resolve(o.a, t), resolve(o.b, t), t, unit);
      if (o.kind !== "fx") return;
      const live = t < o.t1, seed = S.seed + i * 101;
      if (o.fx === "effect") {
        if (live) { FX.layers(o.layers, ...resolve(o.at, t), t - o.t0, seed, unit); shown.push(o.name); }
        return;
      }
      if (o.fx === "trail") {
        if (!live && !o.keep) return;
        const k = V22.ease((t - o.t0) / Math.max(o.t1 - o.t0, .001)), a = bgPoint(o.from), b = bgPoint(o.to_point);
        FX.mark(a, [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k], unit);
        shown.push("trail");
        return;
      }
      if (o.fx === "color_shift") {
        const obj = objects.find(q => q.id === o.at.o);
        if (obj) { obj.art.back.tint = parseInt(String(o.color || "#ff7a3c").replace("#", ""), 16); shown.push(o.fx); }
        return;
      }
      if (!live) return;
      const [x, y] = resolve(o.at, t);
      if (o.fx === "particles") FX.particles(o.type, x, y, t - o.t0, seed, unit);
      if (o.fx === "light") FX.light(x, y, t, seed, unit, o.flicker);
      if (o.fx === "smoke") FX.smoke(x, y, t - o.t0, seed, unit);
      shown.push(o.fx);
    });
    FX.end();
  }

  // QA-র জন্য: শেষ আঁকা ফ্রেমের মাপ (ছবি নয়, সংখ্যা)
  function probe(k) {
    frame(k);
    const t = k / FPS;
    const objs = TL ? Object.fromEntries(objects.map(o => { const q = TL.object(o, t); return [o.id, { state: q.state, open: q.open, holder: q.holder }]; })) : {};
    return { t, k, scenery: scenery.map(e => ({ x: e.s.x, y: e.s.y, rotation: e.s.rotation, near: e.near, react: e.L.react })), effects: shown, attach: grabs.map(g => ({ who: g.who, error: g.error })), objects: objs, path_failed: TL ? TL.failed : [], actors: actors.map(a => {
      const st = a.state, sc = a.screen;
      if (!st) return { id: a.id, x: a.root.x, y: a.root.y, visible: true };
      let hand_err = null;
      if (a.reach && st.reach && st.reach.w > .99 && !st.reach.shake) {
        const d = a.reach.arm, ang = {};
        for (const n of ["uarm_", "farm_"]) ang[n + d] = a.nodes[n + d].rotation;
        const w = V22.rig.wrist(a.rig, d, ang), r = a.root;
        hand_err = Math.hypot(r.x + w[0] * r.scale.x - a.reach.target[0], r.y + w[1] * r.scale.y - a.reach.target[1]) / sc.h;
      }
      let plant = null;                                // মাটিতে থাকা পায়ের অবস্থান (ব্যাকগ্রাউন্ডের সাপেক্ষে)
      const g = a.gait;
      if (g && g.stance && st.walk > .99) {
        const R = a.rig, d = g.stance, at = n => V22.rig.at(R, n + d);
        const th = a.nodes["thigh_" + d].rotation, kn = a.nodes["shin_" + d].rotation;
        const fx = at("thigh_")[0] - Math.sin(th) * at("shin_")[1] - Math.sin(th + kn) * at("foot_")[1];
        plant = { key: d + g.step, x: (a.root.x + fx * a.root.scale.x - bg.x) / bg.width };
      }
      return { id: a.id, actions: st.active, view: a.viewName, plant, limbs: a.rig.limbs, u: st.u, v: st.v, x: a.root.x, y: a.root.y, h: sc.h, action: st.action, alpha: st.alpha, speaking: a.speaking && st.speaking,
               foot_gap: (a.root.y + sc.hop - sc.base_y - (S.explicit ? a.lift || 0 : 0)) / sc.h /* ইচ্ছাকৃত লাফ (অবাক/খুশি) ভুল নয় */, walk: st.walk, sit: st.sit, hand_err,
               blocked: st.walk > .5 && V22.collision.blocked(st.u, st.v, TL.obstacles) };
    }) };
  }

  // ---------------- ইন্টারেক্টিভ পরিবেশ: সব শুধু t থেকে ----------------
  function animateScenery(t) {
    if (!scenery.length) return;
    for (const box of [front, lamps]) { box.position.copyFrom(bg.position); box.scale.copyFrom(bg.scale); }
    const tw = bg.texture.width;
    const places = actors.map(a => ({ u: (a.root.x - bg.x) / bg.width, walk: a.state ? a.state.walk : 0, id: a.id }));
    for (const e of scenery) {
      const L = e.L, s = e.s, speed = L.speed ?? 1.6, phase = L.phase ?? 0, wave = Math.sin(t * speed + phase);
      let x = L.px, y = L.py, rot = 0, sx = 1, sy = 1, alpha = 1;
      for (const a of L.anim) {
        if (a === "sway") rot += (L.amp ?? 3) * Math.PI / 180 * wave;
        if (a === "bob") y += (L.amp ?? 8) * wave;
        if (a === "pulse") { sx *= 1 + (L.amp ?? .04) * wave; sy *= 1 + (L.amp ?? .04) * wave; }
        if (a === "spin") rot += t * speed;
        if (a === "blink") alpha *= .7 + .3 * wave;
        if (a === "drift") x += (L.amp ?? 60) * Math.sin(t * speed + phase);
        if (a === "fall") { const q = (t * speed * .25 + phase) % 1; y += q * (L.amp ?? 250); alpha *= q > .85 ? (1 - q) / .15 : 1; }
      }
      if (L.parallax) x += (W / 2 - (bg.x + bg.width / 2)) * L.parallax / bg.scale.x;
      let near = 0, side = 1;
      const r = L.radius ?? .16, u = L.px / tw;
      for (const p of places) {
        const k = clamp(1 - Math.abs(p.u - u) / r, 0, 1) * (p.walk > .2 ? 1 : .45);
        if (k > near) { near = k; side = p.u <= u ? 1 : -1; }
      }
      e.near = near;
      for (const a of L.react) {
        if (a === "shake") rot += near * .09 * Math.sin(t * 17 + phase);
        if (a === "bend") rot += near * .55 * side;
        if (a === "hop") y -= near * 45 * Math.abs(Math.sin(t * 9));
        if (a === "ripple") { sx *= 1 + near * .12 * Math.sin(t * 11); sy *= 1 - near * .1 * Math.sin(t * 11); }
        if (a === "glow") alpha *= .6 + .4 * near;
        if (a === "flee") {                              // প্রথম যে মুহূর্তে কেউ কাছে আসে, তখন থেকে উড়ে যায়
          let at = null;
          for (let q = 0; q <= t && at === null; q += .1)
            for (const p of actors) {
              const st = TL && TL.actor(p.id, q), pu = st ? st.u : p.x;
              if (Math.abs(pu - u) < r) { at = q; side = pu <= u ? 1 : -1; break; }
            }
          if (at !== null) {
            const d = t - at;
            x += side * d * d * 420 + side * d * 120; y -= d * 330 + Math.abs(Math.sin(d * 16)) * 40;
            sx *= side; e.near = 1;
          }
        }
      }
      s.position.set(x, y); s.rotation = rot; s.scale.set(sx, sy); s.alpha = alpha;
    }
  }

  function frame(k) {
    const total = S.frames / FPS, t = k / FPS, tq = Math.floor(t * ANIM) / ANIM, e = ease(t / total);
    performanceTime = t;
    const amp = tq < S.speech - .25 ? S.env[Math.min(Math.floor(tq * ANIM), S.env.length - 1)] : 0;

    // ক্যামেরা
    const move = S.camera;
    const [z0, z1] = move === "zoom_in" ? [1, 1.1] : move === "zoom_out" ? [1.1, 1] : [1.06, 1.06];
    const scale = (W / bg.texture.width) * (1 + PUSH[S.angle]) * (z0 + (z1 - z0) * e);
    const bw = bg.texture.width * scale, bh = bg.texture.height * scale;
    const pan = move === "pan_left" ? 45 - 90 * e : move === "pan_right" ? -45 + 90 * e : 0;
    const tilt = move === "tilt_up" ? -45 + 90 * e : move === "tilt_down" ? 45 - 90 * e : 0;
    const speaker = S.actors.find(a => a.speaking);
    const focus = .5 + ((speaker ? speaker.x : .5) - .5) * .35;
    let tx = clamp(W / 2 - focus * bw + pan, W - bw, 0);
    let ty = clamp(H * GROUND[S.angle] - S.ground * bh + tilt, H - bh, 0);
    if ((S.emotion === "shock" || S.emotion === "panic") && t < .6) {
      const q = Math.exp(-t * 7) * 12;
      tx += Math.sin(k * 12.9) * q; ty += Math.cos(k * 7.3) * q;
    }
    bg.scale.set(scale);
    bg.position.set(tx, ty);
    let gy = ty + S.ground * bh, person = S.person * bh * ANGLE_K[S.angle];
    if (TL) ({ tx, ty } = stageCamera(t));
    if (TL) { gy = ty + S.ground * bg.height; person = S.person * bg.height * ANGLE_K[S.angle]; }

    camNow = [tx, ty, person];
    for (const p of props) {
      p.node.scale.set(p.scale * person / p.h);
      p.node.position.set(tx + p.u * bw, gy - 4);
      p.node.zIndex = gy - 4;
      if (p.moving) animateProp(p, t);
    }

    for (const a of actors) {
      const st = TL && TL.actor(a.id, t);
      if (st) {                                       // এই মুহূর্তে কোন দিকের রিগ
        const asked = V22.prims.view(S.timeline.ops || [], a.id, t);
        const name = a.views[asked] ? asked : a.views[st.view] ? st.view : "front";
        for (const [n, v] of Object.entries(a.views)) v.root.visible = n === name;
        Object.assign(a, a.views[name]);
        a.viewName = name;
      }
      const speaking = S.explicit ? S.talk.some(d => d.actor === a.id && t >= d.t0 && t < d.t1) : st ? (a.speaking && st.speaking) : a.speaking;
      const depth = st ? V22.world.depthScale(st.v, S.ground) : 1;
      const hpx = person * COUNT_K[actors.length] * a.tall * depth, s = hpx / a.rig.height, say = speaking ? amp : 0;
      let x = a.x * W, walk = 0, hop = 0, dx = 0, tilt_ = Math.sin(tq * 1.3 + a.phase) * .02, squash = 1 + .012 * Math.sin(tq * 5.6 + a.phase);
      if (st) { x = tx + st.u * bg.width; walk = st.walk; }
      if (!st && a.enter && tq < .5) {
        const f = ease(tq / .5);
        x += (1 - f) * (a.x < .5 ? -1 : 1) * W * .75;
        walk = 1 - f * .2;
      }
      a.tall = a.tall || 1;
      let rock = Math.sin(tq * 9) * .05 * walk + Math.sin(tq * .9 + a.phase) * .012;
      if (S.explicit) { tilt_ = 0; rock = Math.sin(tq * 9) * .05 * walk; }
      else tilt_ += Math.sin(tq * 7 + a.phase) * say * .05;
      const mood = S.explicit ? "neutral" : a.emotion;      // explicit: আবেগ শুধু চোখে
      if (["surprised", "excited", "scared"].includes(mood) && tq < .45) hop = .09 * Math.sin(Math.PI * tq / .45) * hpx;
      if (mood === "sad") { tilt_ -= .09; squash *= .985; }
      if (mood === "funny") hop = Math.max(hop, Math.abs(Math.sin(tq * 8)) * .035 * hpx);
      if (mood === "angry" || mood === "scared") dx = Math.sin(tq * 37 + a.phase) * .004 * hpx;
      if (a.speaking) {
        const g = S.gesture;
        if (g === "nod") tilt_ += Math.sin(tq * 8) * .07;
        if (g === "jump") hop = Math.max(hop, Math.abs(Math.sin(tq * 6)) * .06 * hpx);
        if (g === "shake") dx += Math.sin(tq * 22) * .008 * hpx;
        if (g === "lean") rock += .06 * ease(tq / .6) * (a.x < .5 ? 1 : -1);
        if (g === "bounce") squash *= 1 + .03 * Math.sin(tq * 12);
      }
      const base_y = st ? ty + st.v * bg.height : gy;
      const y = base_y - hop - Math.abs(Math.sin(tq * 9)) * .03 * walk * hpx;
      a.root.position.set(x + dx, y);
      a.root.scale.set(a.flip ? -s : s, s);
      a.root.rotation = rock;
      a.root.zIndex = gy + 1;
      const N = a.nodes;
      const angles = a.rig.limbs ? limbs(S.explicit ? { ...a, speaking: false, emotion: "neutral" } : st ? { ...a, speaking } : a, tq, S.explicit ? 0 : say, walk) : {};
      if (st) pose(a, st, angles, s, x, y);
      for (const [name, angle] of Object.entries(angles)) if (N[name]) N[name].rotation = angle;
      if (N.torso) N.torso.scale.set(1, squash);
      N.head.rotation = tilt_;
      const base = a.rig.parts.find(p => p.name === "head").at;
      N.head.position.set(base[0], base[1] - say * .012 * a.rig.height);
      if (a.mouth) {
        const rw = a.rig.width * .035;
        a.mouth.visible = say > .08;
        a.mouth.scale.set(rw, rw * (.35 + say * 1.1));
      }
      const blink = (tq + a.phase) % 3.1 < .12;
      for (const lid of a.lids) lid.visible = blink;
      faces(a, t, say, blink);
      a.shadow.position.set(x, base_y);
      a.shadow.scale.set(a.rig.width * s * .42, a.rig.width * s * .07);
      a.shadow.zIndex = gy - 1;
      if (st) {
        const door = st.door && objects.find(o => o.id === st.door);
        const z = door ? V22.depth(TL.object(door, t).v, 1) : V22.depth(st.v, 5);
        a.root.zIndex = z; a.shadow.zIndex = z - 1;
        a.root.alpha = a.shadow.alpha = st.alpha;
        a.state = st; a.screen = { x: a.root.x, y: a.root.y, s, h: hpx, base_y, hop };
      }
    }
    if (TL) {
      runPrims(t);
      drawObjects(t, tx, ty, person);
      drawEffects(t, tx, ty, person);
      for (const a of actors) {                        // দরজার ভেতরে: ফাঁকের বাইরে অংশ দেয়ালের আড়ালে
        const door = a.state && a.state.door && objects.find(o => o.id === a.state.door);
        for (const v of Object.values(a.views)) v.root.mask = null;
        if (a.clip) a.clip.visible = false;
        if (!door || !door.screen) continue;
        if (!a.clip) { a.clip = new PIXI.Graphics(); a.root.parent.addChild(a.clip); }
        const { x, y, unit } = door.screen, w = door.def.size[0] * unit, h = door.def.size[1] * unit;
        a.clip.clear().rect(x - w / 2, y - h, w, h).fill(0xffffff);
        a.clip.visible = true;
        a.root.mask = a.clip;
      }
    }

    animateScenery(t);
    updateBubble();
    moveEffect(t);
    caption.alpha = S.explicit ? 0 : clamp((t - (S.lead || 0) - .1) / .2, 0, 1);
    for (const c of talkCaps) c.box.visible = t >= c.d.t0 && t < c.d.t1;
    veil.alpha = S.transition === "flash" ? clamp(1 - t / .12, 0, 1) : S.transition === "fade" ? clamp(1 - t / .3, 0, 1) : 0;
    world.filters = S.transition === "blur" && t < .2 ? [new PIXI.BlurFilter({ strength: 14 })] : null;
    app.render();
    return app.canvas.toDataURL("image/jpeg", .92);
  }

  window.stage = { load, frame, probe };
})();
