/* দৃশ্যের timeline চালানো: সব অবস্থা শুধু t থেকে (deterministic) */
((root) => {
  const V = root.V22 = root.V22 || {};
  V.timeline = (tl) => {
    const area = tl.area, obstacles = tl.obstacles || [];
    const actors = tl.actors.map(a => {
      let pos = [a.u, a.v];
      const actions = [...a.actions].sort((x, y) => x.t0 - y.t0).map(x => {
        if (!x.to) return x;
        const path = x.free ? [pos, x.to] : V.path.plan(pos, x.to, obstacles, area, .02);
        pos = x.to;
        return { ...x, path };
      });
      return { ...a, actions };
    });
    return {
      actor: (id, t) => { const a = actors.find(x => x.id === id); return a && V.actorState(a, a.actions, t, tl.poses); },
      object: (o, t) => V.objectState(o, tl.events, t),
      obstacles,
    };
  };
})(typeof window !== "undefined" ? window : globalThis);
