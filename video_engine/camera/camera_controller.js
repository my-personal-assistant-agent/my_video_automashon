/* shot preset + লক্ষ্য → ক্যামেরা {scale, tx, ty}। লক্ষ্য actor/বস্তু/world বিন্দু; ছবির বাইরে যায় না; বদল ০.৬ সেকেন্ডে মসৃণ */
((root) => {
  const V = root.V22 = root.V22 || {};
  const { w: W, h: H } = root.FRAME || { w: 1080, h: 1920 };
  function one(preset, focus, ctx) {
    const scale = ctx.fit * preset.zoom, bw = ctx.tex.width * scale, bh = ctx.tex.height * scale;
    const u = .5 + (focus.u - .5) * preset.track;
    const eye = preset.eye ? (focus.v - ctx.person * preset.eye) * bh - H * .42 : null;
    const tx = V.clamp(W / 2 - u * bw, W - bw, 0);
    const ty = V.clamp(eye === null ? H * .82 - ctx.ground * bh : -eye, H - bh, 0);
    return { scale, tx, ty, bw, bh };
  }
  V.camera = (cues, t, presets, focusOf, ctx) => {
    let i = 0;
    while (i + 1 < cues.length && cues[i + 1].start <= t) i++;
    const c = cues[i], now = one(presets[c.type] || presets.medium, focusOf(c.target, t), ctx);
    if (!i || t - c.start >= .6) return now;
    const p = cues[i - 1], was = one(presets[p.type] || presets.medium, focusOf(p.target, c.start), ctx), k = V.ease((t - c.start) / .6);
    return Object.fromEntries(Object.keys(now).map(n => [n, was[n] + (now[n] - was[n]) * k]));
  };
})(typeof window !== "undefined" ? window : globalThis);
