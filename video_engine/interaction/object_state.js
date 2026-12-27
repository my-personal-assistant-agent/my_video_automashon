/* বস্তুর অবস্থা সময়ের বিশুদ্ধ ফাংশন: শুরুর অবস্থা + ঘটনা। আগের ফ্রেমের ওপর নির্ভর করে না */
((root) => {
  const V = root.V22 = root.V22 || {};
  V.objectState = (obj, events, t) => {
    const s = { state: obj.state, open: obj.state === "open" ? 1 : 0, holder: obj.holder || null, arm: obj.arm || "r", hidden: obj.state === "stowed", u: obj.u, v: obj.v, lift: obj.lift || 0 };
    for (const e of events) {
      if (e.object !== obj.id || t < e.t) continue;
      const k = e.dur ? V.ease((t - e.t) / e.dur) : 1;
      if (e.kind === "open") { s.open = k; s.state = "open"; }
      if (e.kind === "close") { s.open = 1 - k; s.state = k < 1 ? "open" : "closed"; }
      if (e.kind === "hold") { s.holder = e.actor; s.arm = e.arm; s.state = "held"; s.hidden = false; }
      if (e.kind === "stow") { s.holder = null; s.state = "stowed"; s.hidden = true; }
      if (e.kind === "place") { s.holder = null; s.u = e.u; s.v = e.v; s.lift = e.lift; s.state = "placed"; }
      if (e.kind === "state") s.state = e.value;
    }
    return s;
  };
})(typeof window !== "undefined" ? window : globalThis);
