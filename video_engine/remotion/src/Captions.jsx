import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

// শব্দ ধরে ধরে ক্যাপশন: karaoke | pop | box | typewriter। শব্দের সময় অক্ষর-সংখ্যার অনুপাতে।
export const Captions = ({ words, emphasis, start, end, kind, width, height }) => {
  const frame = useCurrentFrame(), { fps } = useVideoConfig();
  const wide = width > height, t = frame / fps;
  const total = words.reduce((n, w) => n + [...w].length + 1, 0) || 1;
  let used = 0;
  const timed = words.map(w => {
    const at = start + (end - start) * used / total;
    used += [...w].length + 1;
    return { w, at, until: start + (end - start) * used / total };
  });
  // একবারে এক পাতা (৬ শব্দ), যাতে লম্বা সংলাপে পর্দা না ঢাকে
  const size = 6, current = Math.max(0, timed.findLastIndex(x => x.at <= t));
  const page = timed.slice(Math.floor(current / size) * size, Math.floor(current / size) * size + size);
  if (!page.length || t < start) return null;

  return (
    <div style={{ position: "absolute", left: 0, right: 0, bottom: wide ? 28 : 160, display: "flex", justifyContent: "center" }}>
      <div style={{ maxWidth: wide ? 1500 : 940, display: "flex", flexWrap: "wrap", justifyContent: "center", gap: "4px 18px",
        padding: "22px 40px", borderRadius: 36, background: kind === "pop" ? "transparent" : "rgba(10,10,20,.75)",
        fontFamily: "bn, sans-serif", fontWeight: 700, fontSize: wide ? 52 : 64, lineHeight: 1.45 }}>
        {page.map(({ w, at, until }, i) => {
          const said = t >= at, now = t >= at && t < until, hot = emphasis.some(e => e && w.includes(e));
          const pop = spring({ frame: frame - Math.round(at * fps), fps, config: { damping: 11, mass: .5 } });
          let style = { color: hot ? "#ffd60a" : "#fff" };
          if (kind === "karaoke") style = { color: now || hot ? "#ffd60a" : said ? "#fff" : "rgba(255,255,255,.45)",
            transform: `scale(${now ? interpolate(pop, [0, 1], [1, 1.08]) : 1})` };
          if (kind === "pop") style = { color: hot ? "#ffd60a" : "#fff", opacity: said ? 1 : 0, transform: `scale(${said ? pop : 0})`,
            textShadow: "0 4px 0 #111, 0 0 18px rgba(0,0,0,.85)" };
          if (kind === "box") style = { color: now ? "#111" : hot ? "#ffd60a" : "#fff", background: now ? "#ffd60a" : "transparent",
            borderRadius: 14, padding: "0 10px", margin: "0 -10px" };
          if (kind === "typewriter") style = { color: hot ? "#ffd60a" : "#fff", opacity: said ? 1 : 0 };
          return <span key={i} style={{ display: "inline-block", ...style }}>{w}</span>;
        })}
      </div>
    </div>
  );
};
