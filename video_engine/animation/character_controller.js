/* একটি actor-এর action তালিকা থেকে t মুহূর্তের অবস্থা: অবস্থান, হাঁটা, বসা, হাতের লক্ষ্য, দৃশ্যমানতা */
((root) => {
  const V = root.V22 = root.V22 || {};
  V.actorState = (actor, actions, t, poses) => {
    const s = { u: actor.u, v: actor.v, walk: 0, sit: actor.sitting ? 1 : 0, alpha: actor.hidden ? 0 : 1, inside: 0, facing: actor.facing || null,
                hold: actor.holding || null, reach: null, gesture: null, speaking: false, action: "idle" };
    for (const a of actions) {
      if (t < a.t0) break;
      const dur = Math.max(a.t1 - a.t0, .001), f = V.clamp((t - a.t0) / dur, 0, 1), live = t < a.t1;
      if (live) s.action = a.type;
      if (a.path) {
        [s.u, s.v] = V.path.along(a.path, V.ease(f));
        if (live) { s.walk = Math.min(1, Math.sin(Math.PI * f) * 2.5); s.facing = a.path[a.path.length - 1][0] < a.path[0][0] ? "left" : "right"; }
      }
      if (a.type === "turn_left") s.facing = "left";
      if (a.type === "turn_right") s.facing = "right";
      if (a.type === "sit_down") s.sit = V.ease(f);
      if (a.type === "stand_up") s.sit = 1 - V.ease(f);
      if (a.type === "enter_room") { s.alpha = 1 - V.clamp((f - .55) / .45, 0, 1); s.inside = f > .5 ? 1 : 0; }
      if (a.type === "exit_room") { s.alpha = V.clamp(f / .45, 0, 1); s.inside = f < .5 ? 1 : 0; }
      if (live && a.point) {                                   // হাত বাড়ানো: ওঠে → ছোঁয় → ফেরে
        const w = f < .4 ? V.ease(f / .4) : f < .7 ? 1 : 1 - V.ease((f - .7) / .3);
        s.reach = { arm: a.arm, point: a.point, w, shake: a.type === "knock" && f > .4 && f < .7 ? Math.sin(t * 28) : 0, object: a.object };
      }
      if (live && (a.type === "wave" || a.type === "point")) s.gesture = { arm: a.arm || "r", pose: poses[a.type], w: V.ease(Math.min(f, 1 - f) * 4), wave: a.type === "wave" };
      if (a.type === "pick_up" && f >= .55) s.hold = { object: a.object, arm: a.arm };
      if (a.type === "put_down" && f >= .55) s.hold = null;
      if (a.type === "speak" && live) s.speaking = true;
    }
    return s;
  };
})(typeof window !== "undefined" ? window : globalThis);
