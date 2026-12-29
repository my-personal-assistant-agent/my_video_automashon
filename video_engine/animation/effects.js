/* ইফেক্ট: particles, light, smoke, trail, color_shift, link, কাপড়ের টান। প্রতিটি শুধু (t, seed)-এর ফাংশন; Math.random নেই।
   একটিই গোল গ্রেডিয়েন্ট টেক্সচার ও আগে বানানো স্প্রাইট (blur ফিল্টার নয়), তাই CPU-তে সস্তা */
((root) => {
  const V = root.V22 = root.V22 || {};
  const hash = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
  const KINDS = { spark: [0xff8c00, 0xffd21e, 620, 1300, .45, 15, "normal"], water: [0x9fd8ff, 0xe8f7ff, 320, 900, .5, 9, "normal"],
                  crumb: [0xf4e3b0, 0xd9a45a, 120, 700, .4, 7, "normal"], dust: [0xc9b28a, 0xe0cfa8, 140, -60, .8, 22, "normal"] };
  V.fx = () => {
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const g = c.getContext("2d"), grad = g.createRadialGradient(64, 64, 2, 64, 64, 63);
    grad.addColorStop(0, "rgba(255,255,255,1)"); grad.addColorStop(.45, "rgba(255,255,255,.75)"); grad.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = grad; g.fillRect(0, 0, 128, 128);
    const tex = PIXI.Texture.from(c), top = new PIXI.Container(), lines = new PIXI.Graphics(), marks = new PIXI.Graphics(), pool = [];
    top.addChild(lines);
    let used = 0;
    const dot = (x, y, size, tint, alpha, blend = "normal") => {
      if (!pool[used]) { const s = new PIXI.Sprite(tex); s.anchor.set(.5); top.addChild(s); pool.push(s); }
      const s = pool[used++];
      s.visible = true; s.position.set(x, y); s.scale.set(size / 64); s.tint = tint; s.alpha = alpha; s.blendMode = blend;
    };
    return {
      top, marks,
      begin() { used = 0; lines.clear(); marks.clear(); },
      end() { for (let i = used; i < pool.length; i++) pool[i].visible = false; },
      particles(type, x, y, t, seed, unit) {
        const [c1, c2, speed, gravity, life, size, blend] = KINDS[type] || KINDS.spark, s = unit / 800;
        for (let i = 0; i < 26; i++) {
          const born = t / life + hash(seed + i), age = (born % 1) * life, n = Math.floor(born) * 31 + i;
          const a = -Math.PI * (.05 + .9 * hash(seed + n)), v = speed * (.3 + .7 * hash(seed + n + 7));
          dot(x + Math.cos(a) * v * age * s, y + (Math.sin(a) * v * age + .5 * gravity * age * age) * s,
              size * s * (1.2 - age / life), i % 3 ? c1 : c2, 1 - age / life, blend);
        }
      },
      light(x, y, t, seed, unit, flicker) {
        const f = flicker ? .55 + .45 * hash(seed + Math.floor(t * 24)) : 1;
        dot(x, y, unit * .2 * f, 0x6fb6ff, .4 * f, "add");
        dot(x, y, unit * .045 * f, 0xffffff, .95, "add");
      },
      smoke(x, y, t, seed, unit) {
        for (let i = 0; i < 9; i++) {
          const p = (t / 1.4 + i / 9) % 1;
          dot(x + Math.sin(p * 5 + hash(seed + i) * 6) * unit * .03, y - p * unit * .3, unit * (.03 + .08 * p), 0x9a9a9a, .3 * (1 - p));
        }
      },
      /* ডেটা থেকে effect (assets/effects বা চরিত্রের built-in): প্রতি স্তর glow | aura | emit | smoke | light */
      layers(list, x, y, t, seed, unit) {
        list.forEach((L, j) => {
          const tint = parseInt((L.color || "#ffffff").slice(1), 16), size = (L.size ?? (L.kind === "emit" ? .02 : .25)) * unit;
          const alpha = L.alpha ?? .6, speed = L.speed ?? (L.kind === "emit" ? .5 : 1), life = L.life ?? .8, s0 = seed + j * 53;
          if (L.kind === "glow") dot(x, y, size * (1 + .12 * Math.sin(t * speed * 6)), tint, alpha, "add");
          else if (L.kind === "aura") {
            const n = L.count ?? 14;
            for (let i = 0; i < n; i++) {
              const a = i / n * Math.PI * 2 + t * speed * 2;
              dot(x + Math.cos(a) * size, y + Math.sin(a) * size * 1.6, size * .55, tint, alpha * (.6 + .4 * Math.sin(t * 5 + i)), "add");
            }
          } else if (L.kind === "emit") {
            for (let i = 0; i < (L.count ?? 24); i++) {
              const born = t / life + hash(s0 + i), age = (born % 1) * life, n = Math.floor(born) * 31 + i;
              const a = hash(s0 + n) * Math.PI * 2, v = speed * unit * (.3 + .7 * hash(s0 + n + 7));
              dot(x + Math.cos(a) * v * age, y + Math.sin(a) * v * age + .5 * (L.gravity ?? 0) * unit * age * age,
                  size * (1.2 - age / life), tint, alpha * (1 - age / life));
            }
          } else if (L.kind === "smoke") this.smoke(x, y, t, s0, unit);
          else if (L.kind === "light") this.light(x, y, t, s0, unit, true);
        });
      },
      mark(a, b, unit) {                                  // ঠান্ডা হওয়া ঝালাইয়ের দাগ
        marks.moveTo(a[0], a[1]).lineTo(b[0], b[1]).stroke({ width: unit * .018, color: 0x5a3a2a, cap: "round" });
        marks.moveTo(a[0], a[1]).lineTo(b[0], b[1]).stroke({ width: unit * .007, color: 0xff9a3c, cap: "round" });
      },
      link(a, b, t, unit) {
        lines.moveTo(a[0], a[1]).quadraticCurveTo((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + unit * (.04 + .006 * Math.sin(t * 6)), b[0], b[1])
          .stroke({ width: Math.max(2, unit * .004), color: 0xf2f2f2 });
        dot(b[0], b[1], unit * .03, 0xe8483c, 1);
      },
      cloth(a, b, unit, color) {                          // টানে লম্বা হওয়া কাপড়
        lines.poly([a[0], a[1] - unit * .05, b[0], b[1] - unit * .008, b[0], b[1] + unit * .008, a[0], a[1] + unit * .03])
          .fill(color).stroke({ width: 4, color: 0x2a1a14 });
      },
    };
  };
})(typeof window !== "undefined" ? window : globalThis);
