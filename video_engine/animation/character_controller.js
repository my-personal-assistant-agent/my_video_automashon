/* একটি actor-এর action তালিকা থেকে t মুহূর্তের অবস্থা: অবস্থান, হাঁটা, বসা, হাতের লক্ষ্য, দৃশ্যমানতা */
((root) => {
  const V = root.V22 = root.V22 || {};
  V.actorState = (actor, actions, t, poses) => {
    const s = { u: actor.u, v: actor.v, walk: 0, sit: actor.sitting ? 1 : 0, alpha: actor.hidden ? 0 : 1, inside: 0, facing: actor.facing || null,
                hold: actor.holding || null, reach: null, gesture: null, speaking: false, action: "idle", view: "front", dist: 0, door: null, active: [] };
    let inDoor = actor.hidden ? actor.door || null : null;
    for (const a of actions) {
      if (t < a.t0) break;
      const dur = Math.max(a.t1 - a.t0, .001), f = V.clamp((t - a.t0) / dur, 0, 1), live = t < a.t1;
      if (live) { s.action = a.type; s.active.push(a.type); }
      if (a.path) {
        [s.u, s.v] = V.path.along(a.path, V.ease(f));
        if (live && (a.type === "walk_to" || a.type === "walk")) {
          s.walk = Math.min(1, Math.sin(Math.PI * f) * 2.5);
          const next = V.path.along(a.path, Math.min(1, V.ease(f) + .03)), prev = V.path.along(a.path, Math.max(0, V.ease(f) - .03));
          const du = next[0] - prev[0], dv = (next[1] - prev[1]) * 1.75;
          const len = a.path.slice(1).reduce((n, p, i) => n + Math.hypot(p[0] - a.path[i][0], (p[1] - a.path[i][1]) * 1.75), 0);
          s.dist = len * V.ease(f);                      // ব্যাকগ্রাউন্ড-প্রস্থ এককে (পা পিছলানো ঠেকাতে)
          if (Math.abs(du) > Math.abs(dv)) { s.view = "side"; s.facing = du < 0 ? "left" : "right"; }
          else if (a.path[a.path.length - 1][1] - a.path[0][1] < -.02) s.view = "back";
        }
      }
      if (a.type === "turn_left") s.facing = "left";
      if (a.type === "turn_right") s.facing = "right";
      if (a.type === "sit_down") s.sit = V.ease(f);
      if (a.type === "stand_up") s.sit = 1 - V.ease(f);
      if (a.type === "enter_room") {
        s.alpha = 1 - V.clamp((f - .8) / .2, 0, 1); s.inside = f > .6 ? 1 : 0;
        if (live && f > .2) { s.view = "back"; s.walk = 1; }
        inDoor = f > .6 ? a.object : null;
      }
      if (a.type === "exit_room") {
        s.alpha = V.clamp(f / .2, 0, 1); s.inside = f < .4 ? 1 : 0;
        if (live) s.walk = f < .9 ? 1 : 0;
        inDoor = f < .4 ? a.object : null;
      }
      if (live && a.point) {                                   // হাত বাড়ানো: ওঠে → ছোঁয় → ফেরে
        const w = f < .4 ? V.ease(f / .4) : f < .7 ? 1 : 1 - V.ease((f - .7) / .3);
        s.reach = { arm: a.arm, point: a.point, w, shake: a.type === "knock" && f > .4 && f < .7 ? Math.sin(t * 28) : 0, object: a.object };
      }
      if (live && (a.type === "wave" || a.type === "point")) s.gesture = { arm: a.arm || "r", pose: poses[a.type], w: V.ease(Math.min(f, 1 - f) * 4), wave: a.type === "wave" };
      if (a.type === "pick_up" && f >= .55) s.hold = { object: a.object, arm: a.arm };
      if (a.type === "put_down" && f >= .55) s.hold = null;
      if (a.type === "speak" && live) s.speaking = true;
    }
    s.door = inDoor;
    return s;
  };
})(typeof window !== "undefined" ? window : globalThis);
