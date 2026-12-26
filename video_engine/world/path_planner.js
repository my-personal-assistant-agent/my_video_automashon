/* গ্রিডের ওপর A* (একই ইনপুটে একই পথ), তারপর সরল রেখায় ছাঁটা */
((root) => {
  const V = root.V22 = root.V22 || {};
  const NU = 41, NV = 9;
  function plan(from, to, obstacles, area, r = 0) {
    const C = V.collision;
    obstacles = obstacles.filter(o => !C.blocked(...from, [o], r) && !C.blocked(...to, [o], r));     // শুরু/গন্তব্য যার ভেতরে
    if (C.clear(from, to, obstacles, r)) return [from, to];
    const [u0, u1] = area.u, [v0, v1] = area.v;
    const pt = (i, j) => [u0 + (u1 - u0) * i / (NU - 1), v0 + (v1 - v0) * j / (NV - 1)];
    const cell = p => [V.clamp(Math.round((p[0] - u0) / (u1 - u0) * (NU - 1)), 0, NU - 1), V.clamp(Math.round((p[1] - v0) / (v1 - v0 || 1) * (NV - 1)), 0, NV - 1)];
    const s = cell(from), g = cell(to), key = c => c[0] * NV + c[1];
    const open = [{ c: s, g: 0, f: 0 }], best = { [key(s)]: 0 }, came = {};
    while (open.length) {
      open.sort((a, b) => a.f - b.f || key(a.c) - key(b.c));
      const cur = open.shift();
      if (key(cur.c) === key(g)) {
        const path = [to];
        for (let c = came[key(g)]; c && key(c) !== key(s); c = came[key(c)]) path.unshift(pt(...c));
        path.unshift(from);
        const out = [path[0]];
        for (let i = 0; i < path.length - 1;) {
          let n = path.length - 1;
          while (n > i + 1 && !C.clear(path[i], path[n], obstacles, r)) n--;
          out.push(path[n]); i = n;
        }
        return out;
      }
      for (const [di, dj] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) {
        const c = [cur.c[0] + di, cur.c[1] + dj];
        if (c[0] < 0 || c[0] >= NU || c[1] < 0 || c[1] >= NV) continue;
        if (key(c) !== key(g) && C.blocked(...pt(...c), obstacles, r)) continue;
        const cost = cur.g + Math.hypot(di, dj);
        if (cost < (best[key(c)] ?? Infinity)) {
          best[key(c)] = cost; came[key(c)] = cur.c;
          open.push({ c, g: cost, f: cost + Math.hypot(g[0] - c[0], g[1] - c[1]) });
        }
      }
    }
    return null;                     // পথ নেই: সোজা হেঁটে ভেদ করা নয়, QA ব্যর্থ করবে
  }
  function along(path, f) {          // পথের f (0..1) অংশের বিন্দু
    const len = path.slice(1).map((p, i) => Math.hypot(p[0] - path[i][0], (p[1] - path[i][1]) * 4));
    let d = f * len.reduce((a, b) => a + b, 0);
    for (let i = 0; i < len.length; i++) {
      if (d <= len[i] || i === len.length - 1) {
        const k = len[i] ? Math.min(d / len[i], 1) : 1;
        return [path[i][0] + (path[i + 1][0] - path[i][0]) * k, path[i][1] + (path[i + 1][1] - path[i][1]) * k];
      }
      d -= len[i];
    }
    return path[0];
  }
  V.path = { plan, along };
})(typeof window !== "undefined" ? window : globalThis);
