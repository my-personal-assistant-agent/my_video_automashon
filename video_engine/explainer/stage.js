// এক্সপ্লেইনার মঞ্চ: spec (JSON) → ক্যানভাস ফ্রেম। একই spec-এ সবসময় একই ছবি (random নেই)।
(() => {
const W = 1080, H = 1920, TAU = Math.PI * 2;
const THEMES = {
  indigo: ['#1e1b4b', '#4338ca', '#fbbf24'], teal: ['#042f2e', '#0f766e', '#fde047'], plum: ['#3b0764', '#9d174d', '#67e8f9'],
  ocean: ['#0c1a3a', '#0369a1', '#fb923c'], forest: ['#14281d', '#3f6212', '#fca5a5'], slate: ['#111827', '#374151', '#34d399'],
};
let spec, T, ctx, canvas, theme, custom, kit;
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const ease = x => 1 - Math.pow(1 - clamp(x), 3);
const back = x => { x = clamp(x); return 1 + 2.7 * Math.pow(x - 1, 3) + 1.7 * Math.pow(x - 1, 2); };
const hash = n => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
const font = (px, w = 700) => `${w} ${px}px bn, "Noto Color Emoji", sans-serif`;

function box(x, y, w, h, r, fill, stroke) {
  ctx.beginPath(); ctx.roundRect(x, y, w, h, r);
  if (fill) { ctx.fillStyle = fill; ctx.fill(); }
  if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 5; ctx.stroke(); }
}
function wrap(text, px, width) {
  ctx.font = font(px);
  const lines = [''];
  for (const word of String(text).split(/\s+/)) {
    const next = lines[lines.length - 1] ? lines[lines.length - 1] + ' ' + word : word;
    if (ctx.measureText(next).width > width && lines[lines.length - 1]) lines.push(word); else lines[lines.length - 1] = next;
  }
  return lines;
}
function text(str, x, y, px, width, color = '#fff', maxLines = 2) {
  if (!str) return;
  let lines = wrap(str, px, width);
  while ((lines.length > maxLines || lines.some(l => ctx.measureText(l).width > width)) && px > 24) lines = wrap(str, px -= 4, width);
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = color;
  lines.forEach((l, i) => ctx.fillText(l, x, y + (i - (lines.length - 1) / 2) * px * 1.35));
}
// নড়াচড়া (ঢোকার পর চলতে থাকে)
function motion(kind, i) {
  const t = T + i * .37, m = { x: 0, y: 0, r: 0, s: 1 };
  if (kind === 'float') m.y = Math.sin(t * 2.2) * 14;
  if (kind === 'pulse') m.s = 1 + Math.sin(t * 4) * .07;
  if (kind === 'shake') m.x = Math.sin(t * 34) * 9 * (Math.sin(t * 3) > 0 ? 1 : 0);
  if (kind === 'spin') m.r = t * 1.4;
  if (kind === 'swing') m.r = Math.sin(t * 3) * .18;
  if (kind === 'bounce') m.y = -Math.abs(Math.sin(t * 3.4)) * 42;
  return m;
}
// ঢোকার ধরন
function enter(kind, p) {
  const e = ease(p), m = { x: 0, y: 0, r: 0, s: 1, sx: 1, a: clamp(p * 2.5) };
  if (kind === 'pop') m.s = back(p);
  if (kind === 'slide') m.x = (1 - e) * -500;
  if (kind === 'rise') m.y = (1 - e) * 320;
  if (kind === 'drop') m.y = (1 - back(p)) * -420;
  if (kind === 'zoom') m.s = 2.4 - 1.4 * e;
  if (kind === 'flip') m.sx = Math.max(.02, back(p));
  if (kind === 'roll') { m.x = (1 - e) * 500; m.r = (1 - e) * 5; }
  return m;
}
function placed(x, y, i, p, draw, moving = true) {
  if (p <= 0) return;
  const a = enter(spec.enter, p), b = moving ? motion(spec.motion, i) : { x: 0, y: 0, r: 0, s: 1 };
  ctx.save(); ctx.globalAlpha *= a.a; ctx.translate(x + a.x + b.x, y + a.y + b.y);
  ctx.scale(a.s * b.s * a.sx, a.s * b.s); draw(a.r, b.r); ctx.restore();
}
function icon(ch, x, y, size, rot = 0) {
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot);
  ctx.font = `${size}px "Noto Color Emoji"`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillStyle = '#fff'; ctx.fillText(ch || '•', 0, size * .04); ctx.restore();
}
function disc(x, y, r, color) { ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.fillStyle = color; ctx.fill(); }
function arrow(x1, y1, x2, y2, p, color) {
  if (p <= 0) return;
  const x = x1 + (x2 - x1) * ease(p), y = y1 + (y2 - y1) * ease(p), a = Math.atan2(y2 - y1, x2 - x1);
  ctx.strokeStyle = color; ctx.lineWidth = 10; ctx.lineCap = 'round';
  ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x, y); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(x - 30 * Math.cos(a - .55), y - 30 * Math.sin(a - .55)); ctx.lineTo(x, y);
  ctx.lineTo(x - 30 * Math.cos(a + .55), y - 30 * Math.sin(a + .55)); ctx.stroke();
  if (p >= 1) { const q = (T * .9) % 1; disc(x1 + (x2 - x1) * q, y1 + (y2 - y1) * q, 11, '#fff'); }  // তথ্য বইছে
}
const card = (w, h, hi) => box(-w / 2, -h / 2, w, h, 40, 'rgba(255,255,255,.13)', hi ? theme[2] : 'rgba(255,255,255,.22)');

// সংখ্যা গোনা: কথার অর্ধেকের মধ্যে ঠিক আসল মানে পৌঁছায়
const count = (v, i = 0) => { const k = ease((T - .1 - i * .15) / Math.max(spec.speech * .5, .5)); return k >= 1 ? v : Math.round(v * k); };

const LAYOUTS = {
  hero(it, at) {
    placed(540, 760, 0, at(0), (r, s) => { disc(0, 0, 270, 'rgba(255,255,255,.1)'); icon(it[0].icon, 0, 0, 330, r + s); });
    placed(540, 1230, 0, at(0), () => text(it[0].label, 0, 0, 78, 900, theme[2]), false);
    it.slice(1).forEach((o, i) => { const a = T * .7 + i * TAU / (it.length - 1);
      placed(540 + Math.cos(a) * 390, 760 + Math.sin(a) * 330, i + 1, at(i + 1), () => icon(o.icon, 0, 0, 120)); });
  },
  flow(it, at) {
    const gap = 1000 / it.length, y = i => 400 + gap * (i + .5);
    it.forEach((o, i) => {
      if (i) arrow(540, y(i - 1) + gap * .31, 540, y(i) - gap * .34, at(i), theme[2]);
      placed(540, y(i), i, at(i), (r, s) => { card(760, gap * .6); icon(o.icon, -270, 0, Math.min(130, gap * .42), r + s); text(o.label, 80, 0, 56, 480); });
    });
  },
  compare(it, at) {
    it.slice(0, 2).forEach((o, i) => placed(i ? 805 : 275, 820, i, at(i), (r, s) => {
      card(470, 700, i === 1); icon(o.icon, 0, -140, 230, r + s); text(o.label, 0, 120, 62, 420, '#fff', 3);
      if (o.note) text(o.note, 0, 270, 44, 420, theme[2], 2);
    }));
    placed(540, 820, 2, at(1), () => { disc(0, 0, 70, theme[2]); text('VS', 0, 4, 54, 120, '#111'); });
  },
  list(it, at) {
    const gap = Math.min(230, 920 / it.length);
    it.forEach((o, i) => placed(540, 440 + gap * (i + .5), i, at(i), (r, s) => {
      card(920, gap * .84); disc(-365, 0, gap * .3, theme[2]); icon(o.icon, -365, 0, gap * .36, r + s); text(o.label, 80, 0, 56, 660);
    }));
  },
  stat(it, at) {
    const o = it[0], p = at(0), shown = count(o.value);
    placed(540, 580, 0, p, (r, s) => icon(o.icon, 0, 0, 260, r + s));
    placed(540, 920, 1, p, () => text((o.prefix || '') + shown.toLocaleString('bn-BD', { maximumFractionDigits: 2 }) + (o.suffix || ''), 0, 0, 240, 940, theme[2], 1), false);
    placed(540, 1150, 2, p, () => text(o.label, 0, 0, 64, 900, '#fff', 3), false);
  },
  bars(it, at) {
    const max = Math.max(...it.map(o => o.value), 1), gap = 940 / it.length;
    it.forEach((o, i) => { const p = at(i), y = 430 + gap * (i + .5), w = Math.max(30, 660 * count(o.value, i) / max);
      placed(540, y, i, p, () => {
        icon(o.icon, -420, 10, 100); text(o.label, -5, -52, 46, 660, '#fff', 1);
        box(-335, -8, 660, 66, 33, 'rgba(255,255,255,.1)'); box(-335, -8, w, 66, 33, theme[2]);
        text(count(o.value, i).toLocaleString('bn-BD', { maximumFractionDigits: 2 }) + (o.suffix || ''), 410, 25, 46, 160, '#fff', 1);
      }, false); });
  },
  cycle(it, at) {
    const pos = i => { const a = -Math.PI / 2 + i * TAU / it.length; return [540 + Math.cos(a) * 340, 840 + Math.sin(a) * 370]; };
    ctx.setLineDash([22, 22]); ctx.lineDashOffset = -T * 90; ctx.strokeStyle = theme[2]; ctx.lineWidth = 8;
    ctx.beginPath(); ctx.ellipse(540, 840, 340, 370, 0, 0, TAU * ease(at(0))); ctx.stroke(); ctx.setLineDash([]);
    it.forEach((o, i) => { const [x, y] = pos(i); placed(x, y, i, at(i), (r, s) => {
      disc(0, 0, 135, theme[0]); card(270, 270, true); icon(o.icon, 0, -34, 120, r + s); text(o.label, 0, 80, 40, 240); }); });
  },
  hub(it, at) {
    const n = it.length - 1;
    const spokes = it.slice(1).map((o, i) => { const a = -Math.PI / 2 + i * TAU / n + (n === 2 ? Math.PI / 2 : 0); return [540 + Math.cos(a) * 360, 850 + Math.sin(a) * 400]; });
    spokes.forEach(([x, y], i) => arrow(540, 850, x, y, at(i + 1), theme[2]));
    placed(540, 850, 0, at(0), (r, s) => { disc(0, 0, 175, theme[1]); card(350, 350, true); icon(it[0].icon, 0, -40, 160, r + s); text(it[0].label, 0, 105, 44, 320); });
    it.slice(1).forEach((o, i) => placed(spokes[i][0], spokes[i][1], i + 1, at(i + 1), () => { disc(0, 0, 120, theme[0]); icon(o.icon, 0, -22, 110); text(o.label, 0, 75, 36, 220); }));
  },
  transfer(it, at) {
    const [a, b] = [it[0], it[1]], load = it[2] || { icon: '✉️', label: '' };
    const P = [[250, 560], [1010, 700], [70, 1060], [830, 1170]];
    ctx.setLineDash([18, 26]); ctx.strokeStyle = 'rgba(255,255,255,.45)'; ctx.lineWidth = 8;
    ctx.beginPath(); ctx.moveTo(...P[0]); ctx.bezierCurveTo(...P[1], ...P[2], ...P[3]); ctx.stroke(); ctx.setLineDash([]);
    [[a, P[0], 0], [b, P[3], 1]].forEach(([o, [x, y], i]) => placed(x, y, i, at(i), () => { card(330, 330, i === 1); icon(o.icon, 0, -35, 170); text(o.label, 0, 105, 46, 300); }));
    if (at(1) >= 1) for (let k = 0; k < 3; k++) {
      const q = (T * .45 + k / 3) % 1, u = 1 - q;
      const at_ = j => u * u * u * P[0][j] + 3 * u * u * q * P[1][j] + 3 * u * q * q * P[2][j] + q * q * q * P[3][j];
      disc(at_(0), at_(1), 62, theme[2]); icon(load.icon, at_(0), at_(1), 76);
      if (!k) text(load.label, at_(0), at_(1) + 105, 40, 300);
    }
  },
  stack(it, at) {
    const h = Math.min(220, 920 / it.length);
    it.forEach((o, i) => placed(540, 1330 - h * (i + .5), i, at(i), (r, s) => {
      card(880 - i * 70, h * .9, i === it.length - 1); icon(o.icon, -280 + i * 35, 0, h * .52, r + s); text(o.label, 60, 0, 52, 500);
    }, false));
  },
  timeline(it, at) {
    const gap = 950 / it.length, y = i => 430 + gap * (i + .5);
    box(232, 430, 12, 950 * ease(at(it.length - 1) * .5 + T / spec.duration), 6, 'rgba(255,255,255,.35)');
    it.forEach((o, i) => placed(238, y(i), i, at(i), (r, s) => {
      disc(0, 0, 66, theme[2]); icon(o.icon, 0, 0, 74, r + s); box(100, -gap * .34, 660, gap * .68, 32, 'rgba(255,255,255,.13)'); text(o.label, 430, 0, 52, 600);
    }));
  },
  crowd(it, at) {
    const o = it[0], n = clamp(Math.round(o.value) || 30, 6, 48), cols = Math.ceil(Math.sqrt(n * 1.1)), cell = 880 / cols;
    for (let i = 0; i < n; i++) {
      const p = clamp((T - .2 - hash(i + spec.seed) * spec.duration * .5) / .35);
      placed(100 + cell * (i % cols + .5), 440 + cell * (Math.floor(i / cols) + .5), i, p, () => icon(o.icon, 0, 0, cell * .68));
    }
    text(o.label, 540, 1350, 66, 900, theme[2]);
  },
};

function background() {
  const g = ctx.createLinearGradient(0, 0, 300, H);
  g.addColorStop(0, theme[0]); g.addColorStop(1, theme[1]); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  for (let i = 0; i < 24; i++) {                  // হালকা ভাসমান বিন্দু
    const x = hash(i + spec.seed) * W, y = (hash(i * 7 + spec.seed) * H - T * (20 + 40 * hash(i * 3)) + H * 8) % H;
    disc(x, y, 4 + 14 * hash(i * 11), 'rgba(255,255,255,.09)');
  }
}
function captions() {
  const words = spec.words, weight = words.map(w => w.length + 2), total = weight.reduce((a, b) => a + b, 0);
  let t = clamp(T / spec.speech) * total, now = 0;
  while (now < words.length - 1 && t > weight[now]) t -= weight[now++];
  const start = Math.floor(now / 4) * 4, part = words.slice(start, start + 4);
  let px = 62; ctx.font = font(px, 800);
  while (ctx.measureText(part.join(' ')).width > 920 && px > 34) ctx.font = font(px -= 3, 800);
  const space = ctx.measureText(' ').width, widths = part.map(w => ctx.measureText(w).width);
  const all = widths.reduce((a, b) => a + b, space * (part.length - 1));
  box(540 - all / 2 - 34, 1420, all + 68, 110, 28, 'rgba(0,0,0,.66)');
  let x = 540 - all / 2;
  ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
  part.forEach((w, i) => { ctx.fillStyle = start + i === now ? theme[2] : '#fff'; ctx.fillText(w, x, 1477); x += widths[i] + space; });
}

window.stage = {
  async load(s) {
    spec = s; theme = THEMES[s.theme] || THEMES.indigo;
    const face = new FontFace('bn', 'url(/font.ttf)', { weight: '100 900' });
    try { document.fonts.add(await face.load()); } catch (e) { console.warn('font', e); }
    await document.fonts.load('64px "Noto Color Emoji"', '🚀');
    canvas = document.createElement('canvas'); canvas.width = W; canvas.height = H; ctx = canvas.getContext('2d');
    document.body.appendChild(canvas);
    custom = null;
    if (s.code) { kit = window.makeKit(ctx, s.speech, s.seed); custom = new Function('kit', 't', '"use strict";\n' + s.code); }
  },
  frame(k) {
    T = k / spec.fps;
    background();
    ctx.save();
    const z = 1 + .045 * (spec.zoom === 'out' ? 1 - T / spec.duration : T / spec.duration);
    ctx.translate(540, 860); ctx.scale(z, z); ctx.translate(-540, -860);
    if (custom) {                                  // এজেন্টের লেখা অ্যানিমেশন: t = ০..১ (কথার সময় জুড়ে)
      let n = spec.seed; Math.random = () => hash(n++ + k);
      ctx.save(); try { custom(kit, clamp(T / spec.speech)); } finally { ctx.restore(); }
    } else {
      const n = spec.items.length, step = spec.speech * .7 / Math.max(n, 1);
      LAYOUTS[spec.layout](spec.items, i => clamp((T - .08 - i * step) / .5));
    }
    ctx.restore();
    placed(540, 250, 9, clamp(T / .4), () => text(spec.headline, 0, 0, 72, 960, '#fff', 2), false);
    captions();
    if (T < .22 && spec.index) { ctx.globalAlpha = 1 - T / .22; background(); ctx.globalAlpha = 1; }
    return canvas.toDataURL('image/jpeg', .92);
  },
};
})();
