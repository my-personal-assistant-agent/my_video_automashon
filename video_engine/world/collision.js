/* মেঝের ওপর আয়তাকার বাধা: {u, v, w, d} (কেন্দ্র, প্রস্থ, গভীরতা; world একক) */
((root) => {
  const V = root.V22 = root.V22 || {};
  const blocked = (u, v, obstacles, r = 0) =>
    obstacles.some(o => Math.abs(u - o.u) < o.w / 2 + r && Math.abs(v - o.v) < o.d / 2);
  const clear = (a, b, obstacles, r) => {
    const n = Math.max(2, Math.ceil(Math.hypot(b[0] - a[0], (b[1] - a[1]) * 4) / .01));
    for (let i = 0; i <= n; i++) if (blocked(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n, obstacles, r)) return false;
    return true;
  };
  V.collision = { blocked, clear };
})(typeof window !== "undefined" ? window : globalThis);
