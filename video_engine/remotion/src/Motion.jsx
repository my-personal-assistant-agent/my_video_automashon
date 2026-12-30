import React from "react";
import { AbsoluteFill, Easing, interpolate, random, spring, useCurrentFrame, useVideoConfig } from "remotion";

// এজেন্টের বেছে নেওয়া Remotion মোশন: ক্যামেরা, ঢোকার ট্রানজিশন, রং-গ্রেড, কণা, টাইটেল ও নিজের বানানো লেয়ার।
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" };

export const Camera = ({ kind, children }) => {
  const frame = useCurrentFrame(), { fps, durationInFrames } = useVideoConfig();
  let scale = 1, x = 0, y = 0;
  if (kind === "punch") scale = 1 + .09 * spring({ frame: frame - 6, fps, config: { damping: 14 } });
  if (kind === "shake") {
    const fade = interpolate(frame, [0, fps], [1, 0], clamp);
    scale = 1.04; x = Math.sin(frame * 2.3) * 16 * fade; y = Math.cos(frame * 3.1) * 12 * fade;
  }
  if (kind === "drift") { scale = 1.06; x = interpolate(frame, [0, durationInFrames], [-24, 24], clamp); }
  return <AbsoluteFill style={{ transform: `translate(${x}px, ${y}px) scale(${scale})` }}>{children}</AbsoluteFill>;
};

export const Enter = ({ kind, children }) => {
  const frame = useCurrentFrame(), { fps } = useVideoConfig();
  const p = interpolate(frame, [0, Math.round(fps * .45)], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  const style = {
    fade: { opacity: p },
    wipe: { clipPath: `inset(0 ${(1 - p) * 100}% 0 0)` },
    slide: { transform: `translateX(${(1 - p) * 100}%)` },
    zoom: { transform: `scale(${1.35 - .35 * p})`, opacity: p },
    iris: { clipPath: `circle(${p * 75}% at 50% 50%)` },
  }[kind] || {};
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      <AbsoluteFill style={style}>{children}</AbsoluteFill>
      {kind === "flash" ? <AbsoluteFill style={{ background: "#fff", opacity: 1 - p }} /> : null}
    </AbsoluteFill>
  );
};

export const Grade = ({ kind }) => {
  const look = {
    warm: { background: "rgba(255,150,50,.22)", mixBlendMode: "soft-light" },
    cold: { background: "rgba(60,130,255,.28)", mixBlendMode: "soft-light" },
    noir: { backdropFilter: "grayscale(1) contrast(1.15)" },
    dream: { background: "radial-gradient(circle, rgba(255,255,255,0) 45%, rgba(255,215,240,.55) 100%)" },
  }[kind];
  return look ? <AbsoluteFill style={look} /> : null;
};

const PARTS = { confetti: ["#ff5c8a", "#ffd60a", "#4cc9f0", "#80ed99"], fireflies: ["#fff1a8"], leaves: ["#6a994e", "#bc6c25"], snow: ["#ffffff"] };

export const Particles = ({ kind, seed }) => {
  const frame = useCurrentFrame(), { fps, width, height } = useVideoConfig(), colors = PARTS[kind];
  if (!colors) return null;
  const t = frame / fps;
  return Array.from({ length: kind === "fireflies" ? 22 : 40 }, (_, i) => {
    const r = n => random(`${seed}-${kind}-${i}-${n}`);
    const speed = .5 + r("v"), size = 10 + r("s") * 14;
    let x = r("x") * width, y = (r("y") * height + t * speed * (kind === "confetti" ? 420 : 160)) % height, rotate = 0, opacity = .9;
    if (kind === "fireflies") { y = r("y") * height * .75 + Math.sin(t * speed + i) * 40; x += Math.cos(t * speed * .7 + i) * 50; opacity = .3 + .7 * Math.abs(Math.sin(t * 2 + i)); }
    else { x += Math.sin(t * 2 * speed + i) * 30; rotate = t * speed * 220 + i * 37; }
    return <div key={i} style={{ position: "absolute", left: x, top: y, width: size, height: kind === "confetti" ? size * 1.7 : kind === "leaves" ? size * .7 : size,
      background: colors[i % colors.length], opacity, transform: `rotate(${rotate}deg)`,
      borderRadius: kind === "leaves" ? "80% 0" : kind === "confetti" ? 2 : "50%",
      boxShadow: kind === "fireflies" ? "0 0 22px 9px rgba(255,240,150,.55)" : "none" }} />;
  });
};

export const Title = ({ text }) => {
  const frame = useCurrentFrame(), { fps, width } = useVideoConfig();
  if (!text) return null;
  const inn = spring({ frame: frame - 4, fps, config: { damping: 13 } });
  const out = interpolate(frame, [fps * 2.1, fps * 2.5], [1, 0], clamp);
  return (
    <div style={{ position: "absolute", top: "9%", left: 0, right: 0, display: "flex", justifyContent: "center", opacity: out }}>
      <div style={{ transform: `translateY(${(1 - inn) * -160}px) scale(${.7 + .3 * inn})`, opacity: inn, maxWidth: width * .86, textAlign: "center",
        fontFamily: "bn, sans-serif", fontWeight: 700, fontSize: 76, lineHeight: 1.4, color: "#fff", padding: "14px 44px",
        background: "linear-gradient(100deg, #d62828, #f77f00)", borderRadius: 26, boxShadow: "0 14px 40px rgba(0,0,0,.4)" }}>{text}</div>
    </div>
  );
};

// এজেন্টের নিজের গ্রাফিক: text | emoji | circle | ring | rect | burst; (x, y) পর্দার অনুপাতে, from → to চলে
export const Layers = ({ layers = [] }) => {
  const frame = useCurrentFrame(), { fps, width, height } = useVideoConfig();
  return layers.map((L, i) => {
    const local = frame - Math.round(L.at * fps), length = Math.round(L.dur * fps);
    if (local < 0 || local >= length) return null;
    const p = L.ease === "spring" ? spring({ frame: local, fps, config: { damping: 12 } })
      : interpolate(local, [0, Math.max(1, length - 1)], [0, 1], { ...clamp, easing: L.ease === "linear" ? Easing.linear : Easing.inOut(Easing.cubic) });
    const v = key => L.from[key] + (L.to[key] - L.from[key]) * p;
    const edge = interpolate(local, [0, 5, length - 6, length], [0, 1, 1, 0], clamp), size = L.size * width;
    let body;
    if (L.type === "text" || L.type === "emoji") body = <span style={{ fontFamily: "bn, sans-serif", fontWeight: 700, fontSize: size, color: L.color,
      whiteSpace: "nowrap", textShadow: L.type === "text" ? "0 4px 0 #111, 0 0 16px rgba(0,0,0,.6)" : "none" }}>{L.text}</span>;
    else if (L.type === "burst") body = <svg width={size} height={size} viewBox="-50 -50 100 100">
      {Array.from({ length: 12 }, (_, k) => <rect key={k} x={-2} y={-48} width={4} height={20} rx={2} fill={L.color} transform={`rotate(${k * 30})`} />)}</svg>;
    else body = <div style={{ width: size, height: L.type === "rect" ? size * .5 : size, borderRadius: L.type === "rect" ? 16 : "50%",
      background: L.type === "ring" ? "transparent" : L.color, border: L.type === "ring" ? `10px solid ${L.color}` : "none" }} />;
    return <div key={i} style={{ position: "absolute", left: v("x") * width, top: v("y") * height, opacity: v("opacity") * edge,
      transform: `translate(-50%, -50%) rotate(${v("rotate")}deg) scale(${v("scale")})` }}>{body}</div>;
  });
};
