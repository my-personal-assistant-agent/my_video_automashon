/* PixiJS (v8) মঞ্চ: load(spec) একবার, তারপর frame(k) প্রতি ফ্রেমে JPEG (data URL) ফেরত দেয়। সব নড়াচড়া k থেকে হিসাব, তাই ফল প্রতিবার এক। */
(() => {
  const W = 1080, H = 1920, FPS = 30, ANIM = 12;
  const ANGLE_K = { wide: .8, medium: 1, close: 1.25 }, COUNT_K = { 1: 1, 2: .9, 3: .78 };
  const GROUND = { wide: .78, medium: .82, close: .9 }, PUSH = { wide: 0, medium: .12, close: .3 };
  const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
  const ease = x => .5 - .5 * Math.cos(Math.PI * clamp(x, 0, 1));
  let app, S, world, bg, actors = [], props = [], fx, fxItems = [], caption, bubble, veil, TL = null, objects = [], performanceTime = 0, camNow = [0, 0, 0];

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

  async function load(spec) {
    S = spec;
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
    const layer = new PIXI.Container();
    layer.sortableChildren = true;
    world.addChild(layer);

    for (const p of S.props) {
      const tex = (await sheet(p.sheet))[p.frame];
      const node = sprite(tex, tex.width / 2, tex.height);
      node.tint = S.tint;
      layer.addChild(node);
      props.push({ ...p, node, h: tex.height });
    }
    if (S.timeline) {
      TL = V22.timeline(S.timeline);
      for (const o of S.timeline.objects) {
        const def = S.timeline.types[o.type], art = V22.art(o.type, def.size);
        art.back.tint = S.tint;
        layer.addChild(art.back);
        if (art.front && art.front.children.length) { art.front.tint = S.tint; layer.addChild(art.front); }
        objects.push({ ...o, def, art });
      }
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

  function makeCaption() {
    const box = new PIXI.Container(), style = { fontFamily: "bn, sans-serif", fontSize: 64, padding: 12 };
    const space = 18, max = 860, line = 108;
    const rows = [[]];
    let used = 0;
    for (const w of S.words) {
      const hot = S.emphasis.some(e => e && w.includes(e));
      const t = new PIXI.Text({ text: w, style: { ...style, fill: hot ? 0xffd60a : 0xffffff } });
      if (used && used + space + t.width > max) { rows.push([]); used = 0; }
      used += (used ? space : 0) + t.width;
      rows[rows.length - 1].push(t);
    }
    const widths = rows.map(r => r.reduce((n, t) => n + t.width, 0) + space * (r.length - 1));
    const bw = Math.max(...widths) + 90, bh = rows.length * line + 40, top = 1760 - bh;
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
    const flip = side ? st.facing === "left" : a.rig.facing !== "front" && st.facing ? (R.facing === "left") === (st.facing === "right") : a.flip;
    a.root.scale.set(flip ? -s : s, s);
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
    N.torso.y = R.parts.find(p => p.name === "torso").at[1];
    a.gait = null;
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
      const local = [(p[0] - a.root.x) / (flip ? -s : s) + st.reach.shake * 8, (p[1] - a.root.y) / s];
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
      let x = tx + st.u * bg.width, y = ty + st.v * bg.height, unit = person * V22.world.depthScale(st.v, S.ground), lift = st.lift;
      let z = V22.depth(st.v, def.pickable ? 3 : o.type === "chair" ? -2 : 0);
      const holder = st.holder && actors.find(a => a.id === st.holder);
      if (holder && V22.rig.has(holder.rig, st.arm)) {
        const ang = {};
        for (const n of ["uarm_", "farm_"]) ang[n + st.arm] = holder.nodes[n + st.arm].rotation;
        const w = V22.rig.wrist(holder.rig, st.arm, ang), r = holder.root;
        x = r.x + w[0] * r.scale.x; y = r.y + w[1] * r.scale.y + def.size[1] * unit * .5; lift = 0;
        z = r.zIndex + 2;
      }
      o.art.back.position.set(x, y - lift * unit);
      o.art.back.scale.set(unit / 1000);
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

  // QA-র জন্য: শেষ আঁকা ফ্রেমের মাপ (ছবি নয়, সংখ্যা)
  function probe(k) {
    frame(k);
    const t = k / FPS;
    const objs = TL ? Object.fromEntries(objects.map(o => { const q = TL.object(o, t); return [o.id, { state: q.state, open: q.open, holder: q.holder }]; })) : {};
    return { t, k, objects: objs, path_failed: TL ? TL.failed : [], actors: actors.map(a => {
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
      return { id: a.id, view: a.viewName, plant, limbs: a.rig.limbs, u: st.u, v: st.v, x: a.root.x, y: a.root.y, h: sc.h, action: st.action, alpha: st.alpha, speaking: a.speaking && st.speaking,
               foot_gap: (a.root.y - sc.base_y) / sc.h, walk: st.walk, sit: st.sit, hand_err,
               blocked: st.walk > .5 && V22.collision.blocked(st.u, st.v, TL.obstacles) };
    }) };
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
    }

    for (const a of actors) {
      const st = TL && TL.actor(a.id, t);
      if (st) {                                       // এই মুহূর্তে কোন দিকের রিগ
        const name = a.views[st.view] ? st.view : "front";
        for (const [n, v] of Object.entries(a.views)) v.root.visible = n === name;
        Object.assign(a, a.views[name]);
        a.viewName = name;
      }
      const speaking = st ? (a.speaking && st.speaking) : a.speaking;
      const depth = st ? V22.world.depthScale(st.v, S.ground) : 1;
      const hpx = person * COUNT_K[actors.length] * a.tall * depth, s = hpx / a.rig.height, say = speaking ? amp : 0;
      let x = a.x * W, walk = 0, hop = 0, dx = 0, tilt_ = Math.sin(tq * 1.3 + a.phase) * .02, squash = 1 + .012 * Math.sin(tq * 5.6 + a.phase);
      if (st) { x = tx + st.u * bg.width; walk = st.walk; }
      if (!st && a.enter && tq < .5) {
        const f = ease(tq / .5);
        x += (1 - f) * (a.x < .5 ? -1 : 1) * W * .75;
        walk = 1 - f * .2;
      }
      let rock = Math.sin(tq * 9) * .05 * walk + Math.sin(tq * .9 + a.phase) * .012;
      tilt_ += Math.sin(tq * 7 + a.phase) * say * .05;
      if (["surprised", "excited", "scared"].includes(a.emotion) && tq < .45) hop = .09 * Math.sin(Math.PI * tq / .45) * hpx;
      if (a.emotion === "sad") { tilt_ -= .09; squash *= .985; }
      if (a.emotion === "funny") hop = Math.max(hop, Math.abs(Math.sin(tq * 8)) * .035 * hpx);
      if (a.emotion === "angry" || a.emotion === "scared") dx = Math.sin(tq * 37 + a.phase) * .004 * hpx;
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
      const angles = a.rig.limbs ? limbs(st ? { ...a, speaking } : a, tq, say, walk) : {};
      if (st) pose(a, st, angles, s, x, y);
      for (const [name, angle] of Object.entries(angles)) if (N[name]) N[name].rotation = angle;
      N.torso.scale.set(1, squash);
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
      a.shadow.position.set(x, base_y);
      a.shadow.scale.set(a.rig.width * s * .42, a.rig.width * s * .07);
      a.shadow.zIndex = gy - 1;
      if (st) {
        const door = st.door && objects.find(o => o.id === st.door);
        const z = door ? V22.depth(TL.object(door, t).v, 1) : V22.depth(st.v, 5);
        a.root.zIndex = z; a.shadow.zIndex = z - 1;
        a.root.alpha = a.shadow.alpha = st.alpha;
        a.state = st; a.screen = { x: a.root.x, y: a.root.y, s, h: hpx, base_y };
      }
    }
    if (TL) {
      drawObjects(t, tx, ty, person);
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

    updateBubble();
    moveEffect(t);
    caption.alpha = clamp((t - (S.lead || 0) - .1) / .2, 0, 1);
    veil.alpha = S.transition === "flash" ? clamp(1 - t / .12, 0, 1) : S.transition === "fade" ? clamp(1 - t / .3, 0, 1) : 0;
    world.filters = S.transition === "blur" && t < .2 ? [new PIXI.BlurFilter({ strength: 14 })] : null;
    app.render();
    return app.canvas.toDataURL("image/jpeg", .92);
  }

  window.stage = { load, frame, probe };
})();
