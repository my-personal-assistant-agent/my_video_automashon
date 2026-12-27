/* রেসিপির মৌলিক ধাপ (move, attach, pose, face, link) থেকে t মুহূর্তের হিসাব। সব শুধু t থেকে, আগের ফ্রেম নয়।
   ctx: { resolve(ref, t) → পর্দার বিন্দু, offset(use, actor) → হাতিয়ারের grip থেকে বিন্দুটির দূরত্ব } */
((root) => {
  const V = root.V22 = root.V22 || {};
  const lerp = (a, b, k) => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k];
  const k = (op, t) => V.ease((t - op.t0) / Math.max(op.t1 - op.t0, .001));
  const active = (ops, kind, who, t) => ops.filter(o => o.kind === kind && o.who === who && t >= o.t0 && t < o.t1);
  V.prims = {
    dir: (ops, who, t) => { let d = 0; for (const o of ops) if (o.kind === "dir" && o.who === who && t >= o.t0) d = o.dir; return d; },
    face: (ops, who, t) => active(ops, "face", who, t).map(o => o.face),
    pose(ops, who, t, angles) {
      for (const o of active(ops, "pose", who, t)) {
        const w = V.ease(Math.min(t - o.t0, o.t1 - t) / .25);
        for (const [n, v] of Object.entries(o.angles)) angles[n] = (angles[n] || 0) * (1 - w) + v * w;
      }
    },
    /* actor.root-এর সরণ (চরিত্র-উচ্চতার এককে) */
    offset(ops, who, t) {
      let x = 0, y = 0;
      for (const o of ops) if (o.kind === "root" && o.who === who && t >= o.t0) { x += o.dx * k(o, t); y += o.dy * k(o, t); }
      return [x, y];
    },
    /* প্রতিটি অঙ্গের এখনকার লক্ষ্য (একসাথে একাধিক): { limb: {pos, w, released} } */
    targets(ops, who, t, rest, ctx) {
      const out = {};
      for (const o of ops) {
        if (o.kind !== "move" || o.who !== who || t < o.t0) continue;
        let goal = ctx.resolve(o.to, t);
        if (o.use) { const d = ctx.offset(o.use, who); goal = [goal[0] - d[0], goal[1] - d[1]]; }
        const cur = out[o.limb] || { pos: rest(o.limb), end: o.end };
        out[o.limb] = { pos: lerp(cur.pos, goal, k(o, t)), end: o.end };
      }
      for (const [limb, s] of Object.entries(out)) {
        s.w = t <= s.end ? 1 : 1 - V.ease((t - s.end) / .3);
        s.pos = lerp(rest(limb), s.pos, s.w);
      }
      return out;
    },
    attached: (ops, who, t) => active(ops, "attach", who, t),
  };
})(typeof window !== "undefined" ? window : globalThis);
