/* PixiJS (v8) মঞ্চ: load(spec) একবার, তারপর frame(k) প্রতি ফ্রেমে JPEG (data URL) ফেরত দেয়। সব নড়াচড়া k থেকে হিসাব, তাই ফল প্রতিবার এক। */
(() => {
  const W = 1080, H = 1920, FPS = 30, ANIM = 12;
  const ANGLE_K = { wide: .8, medium: 1, close: 1.25 }, COUNT_K = { 1: 1, 2: .9, 3: .78 };
  const GROUND = { wide: .78, medium: .82, close: .9 }, PUSH = { wide: 0, medium: .12, close: .3 };
  const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
  const ease = x => .5 - .5 * Math.cos(Math.PI * clamp(x, 0, 1));
  let app, S, world, bg, actors = [], props = [], fx, fxItems = [], caption, veil;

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
    for (const a of S.actors) {
      const tex = await sheet(a.sheet), R = a.rig;
      const root = new PIXI.Container(), shadow = new PIXI.Graphics(), nodes = { root };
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
      shadow.ellipse(0, 0, 1, 1).fill({ color: 0x000000, alpha: .3 });
      layer.addChild(shadow, root);
      actors.push({ ...a, root, nodes, mouth, lids, shadow });
    }

    fx = new PIXI.Container();
    app.stage.addChild(fx);
    makeEffect();
    caption = makeCaption();
    app.stage.addChild(caption);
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

  function frame(k) {
    const total = S.frames / FPS, t = k / FPS, tq = Math.floor(t * ANIM) / ANIM, e = ease(t / total);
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
    const gy = ty + S.ground * bh, person = S.person * bh * ANGLE_K[S.angle];

    for (const p of props) {
      p.node.scale.set(p.scale * person / p.h);
      p.node.position.set(tx + p.u * bw, gy - 4);
      p.node.zIndex = gy - 4;
    }

    for (const a of actors) {
      const hpx = person * COUNT_K[actors.length] * a.tall, s = hpx / a.rig.height, say = a.speaking ? amp : 0;
      let x = a.x * W, walk = 0, hop = 0, dx = 0, tilt_ = Math.sin(tq * 1.3 + a.phase) * .02, squash = 1 + .012 * Math.sin(tq * 5.6 + a.phase);
      if (a.enter && tq < .5) {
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
      const y = gy - hop - Math.abs(Math.sin(tq * 9)) * .03 * walk * hpx;
      a.root.position.set(x + dx, y);
      a.root.scale.set(a.flip ? -s : s, s);
      a.root.rotation = rock;
      a.root.zIndex = gy + 1;
      const N = a.nodes;
      for (const [name, angle] of Object.entries(a.rig.limbs ? limbs(a, tq, say, walk) : {})) if (N[name]) N[name].rotation = angle;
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
      a.shadow.position.set(x, gy);
      a.shadow.scale.set(a.rig.width * s * .42, a.rig.width * s * .07);
      a.shadow.zIndex = gy - 1;
    }

    moveEffect(t);
    caption.alpha = clamp((t - .1) / .2, 0, 1);
    veil.alpha = S.transition === "flash" ? clamp(1 - t / .12, 0, 1) : S.transition === "fade" ? clamp(1 - t / .3, 0, 1) : 0;
    world.filters = S.transition === "blur" && t < .2 ? [new PIXI.BlurFilter({ strength: 14 })] : null;
    app.render();
    return app.canvas.toDataURL("image/jpeg", .92);
  }

  window.stage = { load, frame };
})();
