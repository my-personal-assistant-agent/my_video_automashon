/* কাট-আউট রিগে হাত পৌঁছানো (২-হাড় IK) ও হাতের অবস্থান (FK)। সব হিসাব রিগের পিক্সেলে, root = পা */
((root) => {
  const V = root.V22 = root.V22 || {};
  const rot = (p, a) => [p[0] * Math.cos(a) - p[1] * Math.sin(a), p[0] * Math.sin(a) + p[1] * Math.cos(a)];
  const add = (a, b) => [a[0] + b[0], a[1] + b[1]];
  const at = (rig, n) => rig.parts.find(p => p.name === n)?.at;
  const has = (rig, side) => rig.limbs && ["uarm_", "farm_", "hand_"].every(n => at(rig, n + side));
  function reach(rig, side, target) {      // target: rig-root স্থানাঙ্ক; ফল: {uarm, farm} ঘূর্ণন
    const T = at(rig, "torso"), S = add(T, at(rig, "uarm_" + side)), E = at(rig, "farm_" + side), H = at(rig, "hand_" + side);
    const l1 = Math.hypot(...E), l2 = Math.hypot(...H), dx = target[0] - S[0], dy = target[1] - S[1];
    const d = V.clamp(Math.hypot(dx, dy), Math.abs(l1 - l2) + 1, l1 + l2 - .5);
    const out = side === "l" ? 1 : -1;
    const bend = Math.acos(V.clamp((d * d - l1 * l1 - l2 * l2) / (2 * l1 * l2), -1, 1)) * -out;
    const elbowOff = Math.atan2(l2 * Math.sin(bend), l1 + l2 * Math.cos(bend));
    const upper = Math.atan2(dy, dx) - elbowOff - Math.atan2(E[1], E[0]);
    const fore = bend + Math.atan2(E[1], E[0]) - Math.atan2(H[1], H[0]);
    const wrap = a => Math.atan2(Math.sin(a), Math.cos(a));
    return { uarm: wrap(upper), farm: wrap(fore) };
  }
  function wrist(rig, side, angles) {
    const T = at(rig, "torso"), a = angles["uarm_" + side] || 0, b = a + (angles["farm_" + side] || 0);
    return add(add(add(T, at(rig, "uarm_" + side)), rot(at(rig, "farm_" + side), a)), rot(at(rig, "hand_" + side), b));
  }
  // যেকোনো রিগের যেকোনো বিন্দু (মুখ, থাবা, হেম) → rig-root স্থানাঙ্ক। অভিভাবক ধরে ওপরে ওঠা
  function chain(rig, name, local, angles) {
    let p = local;
    for (let part = rig.parts.find(q => q.name === name); part; part = rig.parts.find(q => q.name === part.parent))
      p = add(part.at, rot(p, angles[part.name] || 0));
    return p;
  }
  function point(rig, name, angles = {}, dir = 1) {
    const h = rig.height;
    if (name === "root") return [0, 0];
    if (name === "hem") return [dir * h * .12, -h * .2];
    if (name === "mouth") return chain(rig, "head", rig.points?.mouth || rig.mouth || [0, -h * .08], angles);
    if (name === "head") return chain(rig, "head", [0, -h * .1], angles);
    const a = rig.anchors?.[name];                        // চরিত্রের SVG-তে দেওয়া anchor
    if (a) return chain(rig, a.part, a.at, angles);
    if (name === "chest") return chain(rig, "torso", [0, -h * .18], angles);
    if (name === "center") return [0, -h * .5];
    return chain(rig, name, [0, 0], angles);             // hand_l / hand_r = কবজি
  }
  V.rig = { has, reach, wrist, at, point };
})(typeof window !== "undefined" ? window : globalThis);
