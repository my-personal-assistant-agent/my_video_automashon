// অ্যানিমেশন সরঞ্জাম: এজেন্টের লেখা কোড এগুলো জোড়া দিয়ে যেকোনো কাজ দেখায়। সব ডাক একই t-তে একই ছবি আঁকে।
window.makeKit = (ctx, seconds, seed) => {
const TAU = Math.PI * 2;
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const lerp = (a, b, k) => Array.isArray(a) ? a.map((v, i) => v + (b[i] - v) * k) : a + (b - a) * k;
const ease = k => { k = clamp(k); return k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2; };
const seg = (t, a, b) => ease((t - a) / Math.max(b - a, 1e-6));
const keys = (t, list) => {                      // [[সময়, মান], ...] মাঝের মান মসৃণভাবে
  if (t <= list[0][0]) return list[0][1];
  for (let i = 1; i < list.length; i++) if (t <= list[i][0]) return lerp(list[i - 1][1], list[i][1], seg(t, list[i - 1][0], list[i][0]));
  return list[list.length - 1][1];
};
const hash = n => { const s = Math.sin(n * 127.1 + seed * 13.7) * 43758.5453; return s - Math.floor(s); };
const paint = (o = {}) => {
  if (o.fill) { ctx.fillStyle = o.fill; ctx.fill(); }
  if (o.stroke) { ctx.strokeStyle = o.stroke; ctx.lineWidth = o.width || 6; ctx.stroke(); }
};
const rect = (x, y, w, h, o = {}) => { ctx.save();           // ঘোরানো না হলে স্থানাঙ্ক বদলায় না, যাতে gradient ঠিক বসে
  if (o.rot) { ctx.translate(x + w / 2, y + h / 2); ctx.rotate(o.rot); ctx.translate(-x - w / 2, -y - h / 2); }
  ctx.beginPath(); ctx.roundRect(x, y, w, h, Math.max(0, Math.min(o.r || 0, w / 2, h / 2))); paint(o); ctx.restore(); };
const circle = (x, y, r, o = {}) => { ctx.beginPath(); ctx.arc(x, y, Math.max(0, r), 0, TAU); paint(o); };
const poly = (pts, o = {}) => { ctx.beginPath(); pts.forEach((p, i) => ctx[i ? 'lineTo' : 'moveTo'](p[0], p[1])); if (o.close !== false) ctx.closePath(); paint(o); };
const line = (pts, o = {}) => {                  // progress দিলে রেখাটা ধীরে আঁকা হয়
  const len = pts.slice(1).map((p, i) => Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1]));
  let left = len.reduce((a, b) => a + b, 0) * clamp(o.progress === undefined ? 1 : o.progress);
  ctx.save(); ctx.strokeStyle = o.color || '#fff'; ctx.lineWidth = o.width || 8; ctx.lineCap = ctx.lineJoin = 'round';
  if (o.dash) { ctx.setLineDash(o.dash); ctx.lineDashOffset = o.offset || 0; }
  ctx.beginPath(); ctx.moveTo(...pts[0]);
  len.forEach((l, i) => { if (left > 0) ctx.lineTo(...lerp(pts[i], pts[i + 1], clamp(left / (l || 1)))); left -= l; });
  ctx.stroke(); ctx.restore();
};
const arrow = (x1, y1, x2, y2, o = {}) => {
  const p = clamp(o.progress === undefined ? 1 : o.progress); if (!p) return;
  const [x, y] = lerp([x1, y1], [x2, y2], p), a = Math.atan2(y2 - y1, x2 - x1);
  line([[x1, y1], [x, y]], o);
  line([[x - 34 * Math.cos(a - .55), y - 34 * Math.sin(a - .55)], [x, y], [x - 34 * Math.cos(a + .55), y - 34 * Math.sin(a + .55)]], o);
};
const text = (str, x, y, o = {}) => { ctx.save(); let px = o.size || 48; const f = () => `700 ${px}px bn, sans-serif`; ctx.font = f();
  while (ctx.measureText(str).width > (o.maxWidth || 900) && px > 22) { px -= 3; ctx.font = f(); }
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = o.color || '#fff'; ctx.fillText(str, x, y); ctx.restore(); };
const emoji = (ch, x, y, size = 100, rot = 0) => { ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.font = `${size}px "Noto Color Emoji"`;
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = '#fff'; ctx.fillText(ch, 0, size * .04); ctx.restore(); };
const glow = (x, y, r, color = '#bfe3ff', power = 1) => { if (power <= 0 || r <= 0) return; ctx.save();
  ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = clamp(power);
  const g = ctx.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, '#ffffff'); g.addColorStop(.18, color); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g; circle(x, y, r); ctx.fill(); ctx.restore(); };
// কণা: একটা উৎস থেকে ছিটকে পড়া (স্ফুলিঙ্গ), ওপরে ওঠা (ধোঁয়া/বাষ্প), নিচে ঝরা (তরল)
const particles = (x, y, t, count, fn) => { for (let i = 0; i < count; i++) fn((t * seconds * (1.2 + hash(i)) + hash(i + 99)) % 1, hash(i + 7), hash(i + 31), i); };
const sparks = (x, y, t, power = 1, color = '#ffd166') => { if (power <= 0) return; particles(x, y, t, Math.round(46 * clamp(power)), (q, a, b) => {
  const dir = -Math.PI * (.05 + .9 * a), v = 130 + 240 * b, at = k => [x + Math.cos(dir) * v * k, y + Math.sin(dir) * v * k + 320 * k * k];
  ctx.globalAlpha = 1 - q; line([at(Math.max(q - .07, 0)), at(q)], { color: b > .6 ? '#fff' : color, width: 6 }); ctx.globalAlpha = 1; }); };
const smoke = (x, y, t, power = 1, color = '220,225,235') => { if (power <= 0) return; particles(x, y, t * .5, 12, (q, a) =>
  circle(x + (a - .5) * 90 + Math.sin(q * 5 + a * 9) * 30, y - q * 280, 16 + q * 52, { fill: `rgba(${color},${.28 * (1 - q) * clamp(power)})` })); };
const drops = (x, y, height, t, power = 1, color = '#60a5fa') => { if (power <= 0) return; particles(x, y, t, 26, (q, a) =>
  circle(x + (a - .5) * 34, y + q * q * height, 9, { fill: color })); };
const flame = (x, y, size, t) => [['#ef4444', 1], ['#fb923c', .7], ['#fde047', .4]].forEach(([c, k], i) => {
  const s = size * k * (1 + .12 * Math.sin(t * seconds * 23 + i));
  ctx.beginPath(); ctx.moveTo(x - s * .5, y); ctx.quadraticCurveTo(x - s * .5, y - s * .7, x + Math.sin(t * seconds * 11) * s * .12, y - s * 1.5);
  ctx.quadraticCurveTo(x + s * .5, y - s * .7, x + s * .5, y); ctx.quadraticCurveTo(x, y + s * .4, x - s * .5, y); paint({ fill: c }); });
const gear = (x, y, r, angle = 0, teeth = 10, color = '#94a3b8') => { const pts = [];
  for (let i = 0; i < teeth * 4; i++) { const a = angle + i * TAU / (teeth * 4), k = i % 4 < 2 ? 1 : .8; pts.push([x + Math.cos(a) * r * k, y + Math.sin(a) * r * k]); }
  poly(pts, { fill: color }); circle(x, y, r * .28, { fill: '#1f2937' }); };
// ধাতুর টুকরা; heat 0..1, hotX = কোন জায়গায় গরম (তাপে রং: ধূসর → লাল → কমলা)
const metal = (x, y, w, h, o = {}) => {
  const g = ctx.createLinearGradient(0, y, 0, y + h); g.addColorStop(0, '#e5e7eb'); g.addColorStop(.45, '#9ca3af'); g.addColorStop(1, '#4b5563');
  rect(x, y, w, h, { fill: g, r: o.r || 8 });
  const heat = clamp(o.heat || 0); if (!heat) return;
  const hx = o.hotX === undefined ? x + w / 2 : o.hotX, reach = o.reach || 130;
  const rg = ctx.createLinearGradient(hx - reach, 0, hx + reach, 0), hot = heat > .66 ? '255,190,60' : heat > .33 ? '249,115,22' : '190,40,30';
  rg.addColorStop(0, `rgba(${hot},0)`); rg.addColorStop(.5, `rgba(${hot},${Math.min(1, heat * 1.3)})`); rg.addColorStop(1, `rgba(${hot},0)`);
  rect(x, y, w, h, { fill: rg, r: o.r || 8 });
};
// জোড়ার দাগ / সেলাই / আঠা: বিন্দু থেকে বিন্দুতে ঢেউ-ঢেউ দাগ
const bead = (x1, y1, x2, y2, progress = 1, color = '#d1d5db', size = 16) => { const n = Math.floor(Math.hypot(x2 - x1, y2 - y1) / (size * .8));
  for (let i = 0; i <= n * clamp(progress); i++) circle(...lerp([x1, y1], [x2, y2], n ? i / n : 0), size, { fill: color, stroke: '#4b5563', width: 3 }); };
// মানুষ: (x,y) = পায়ের তলা। hand দিলে ডান হাত সেখানে পৌঁছায় (IK)। ফেরত দেয় হাতের আসল অবস্থান
const person = (o = {}) => {
  const s = o.scale || 1, dir = o.flip ? -1 : 1, x = o.x || 300, y = o.y || 1300, shirt = o.shirt || '#2563eb', skin = o.skin || '#e0ac7e';
  const sh = [x + 25 * s * dir, y - 330 * s], U = 135 * s, F = 135 * s;
  const arm = (from, to, color) => {
    let dx = to[0] - from[0], dy = to[1] - from[1], d = clamp(Math.hypot(dx, dy), 20 * s, U + F - 1), a = Math.atan2(dy, dx);
    const bend = Math.acos(clamp((U * U + d * d - F * F) / (2 * U * d), -1, 1)), at = k => [from[0] + U * Math.cos(a + bend * k), from[1] + U * Math.sin(a + bend * k)];
    const e = at(1)[1] > at(-1)[1] ? at(1) : at(-1);          // কনুই সবসময় নিচের দিকে
    const hand = [from[0] + d * Math.cos(a), from[1] + d * Math.sin(a)];
    line([from, e, hand], { color, width: 44 * s }); circle(...hand, 27 * s, { fill: skin }); return hand;
  };
  const idle = [x - 95 * s * dir, y - 150 * s];
  arm([x - 35 * s * dir, y - 325 * s], o.hand2 || idle, '#1e3a8a');
  [-45, 45].forEach(k => { line([[x + k * s * .6, y - 180 * s], [x + k * s, y - 8 * s]], { color: '#1f2937', width: 52 * s });
    rect(x + k * s - 34 * s + 12 * s * dir, y - 22 * s, 68 * s, 28 * s, { fill: '#111827', r: 12 * s }); });
  rect(x - 80 * s, y - 365 * s, 160 * s, 210 * s, { fill: shirt, r: 55 * s });
  const hx = x + 10 * s * dir, hy = y - 445 * s;
  circle(hx, hy, 78 * s, { fill: skin });
  ctx.save(); ctx.beginPath(); ctx.arc(hx, hy - 4 * s, 80 * s, Math.PI, TAU); paint({ fill: '#2b2118' }); ctx.restore();
  if (o.wear === 'mask') { rect(hx - 62 * s, hy - 48 * s, 140 * s, 128 * s, { fill: '#374151', r: 30 * s }); rect(hx - 25 * s + 14 * s * dir, hy - 14 * s, 86 * s, 36 * s, { fill: '#0f172a', stroke: '#9ca3af', width: 5 * s, r: 8 * s }); }
  else {
    [-8, 44].forEach(k => circle(hx + k * s * dir, hy - 4 * s, 9 * s, { fill: '#111' }));
    const mx = hx + 18 * s * dir;
    ctx.beginPath(); if (o.face === 'surprised') ctx.arc(mx, hy + 36 * s, 14 * s, 0, TAU);
    else if (o.face === 'focus') { ctx.moveTo(mx - 16 * s, hy + 34 * s); ctx.lineTo(mx + 16 * s, hy + 34 * s); }
    else ctx.arc(mx, hy + 22 * s, 24 * s, .15 * Math.PI, .85 * Math.PI);
    paint({ stroke: '#111', width: 6 * s });
    if (o.wear === 'glasses') [-8, 44].forEach(k => circle(hx + k * s * dir, hy - 4 * s, 23 * s, { stroke: '#111827', width: 6 * s }));
  }
  if (o.wear === 'helmet' || o.wear === 'cap') { ctx.beginPath(); ctx.arc(hx, hy - 28 * s, 84 * s, Math.PI, TAU); paint({ fill: o.wear === 'helmet' ? '#facc15' : '#dc2626' });
    rect(hx - 92 * s, hy - 36 * s, 184 * s, 18 * s, { fill: o.wear === 'helmet' ? '#eab308' : '#b91c1c', r: 9 * s }); }
  return { hand: arm(sh, o.hand || [x + 95 * s * dir, y - 150 * s], shirt), head: [hx, hy] };
};
return { ctx, seconds, clamp, lerp, ease, seg, keys, hash, rect, circle, poly, line, arrow, text, emoji, glow, sparks, smoke, drops, flame, gear, metal, bead, person };
};
