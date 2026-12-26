/* world (u,v): ব্যাকগ্রাউন্ড ছবির অনুপাতে পায়ের অবস্থান। ক্যামেরা বদলালেও world বদলায় না */
((root) => {
  const V = root.V22 = root.V22 || {};
  const clamp = (v, a, b) => Math.min(Math.max(v, a), b);
  V.clamp = clamp;
  V.ease = x => .5 - .5 * Math.cos(Math.PI * clamp(x, 0, 1));
  V.world = {
    depthScale: (v, ground) => clamp(1 + (v - ground) * 2.2, .85, 1.1),      // নিচে (সামনে) বড়
    toScreen: (u, v, cam) => [cam.tx + u * cam.bw, cam.ty + v * cam.bh],
  };
})(typeof window !== "undefined" ? window : globalThis);
