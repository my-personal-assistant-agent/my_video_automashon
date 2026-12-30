import React from "react";

// দৃশ্য-কাঠামো → SVG কম্পোনেন্ট। ছবি <image>, আকৃতি <path>, লেখা <text>, রং-বদল <filter>, মুখোশ <clipPath>।
const hex = c => "#" + (c >>> 0).toString(16).padStart(6, "0");
const matrix = m => `matrix(${m.a} ${m.b} ${m.c} ${m.d} ${m.e} ${m.f})`;

const Picture = ({ node, tint }) => {
  const t = node.texture, x = -node.anchor.x * t.width, y = -node.anchor.y * t.height;
  const sheetW = t.source.naturalWidth || t.source.width, sheetH = t.source.naturalHeight || t.source.height;
  return (
    <svg x={x} y={y} width={t.width} height={t.height} viewBox={`${t.sx} ${t.sy} ${t.width} ${t.height}`}
      overflow="hidden" preserveAspectRatio="none" style={node.blendMode === "add" ? { mixBlendMode: "plus-lighter" } : undefined}>
      <image href={t.href} width={sheetW} height={sheetH} preserveAspectRatio="none"
        filter={tint === 0xffffff ? undefined : `url(#tint-${tint})`} />
    </svg>
  );
};

const Shapes = ({ node, tint }) => node.ops.map(({ kind, path, style }, i) => {
  const color = hex(window.S2D.mul(tint, style.color ?? 0xffffff)), alpha = style.alpha ?? 1;
  return kind === "fill"
    ? <path key={i} d={path.join("")} fill={color} fillOpacity={alpha} />
    : <path key={i} d={path.join("")} fill="none" stroke={color} strokeOpacity={alpha}
        strokeWidth={style.width ?? 1} strokeLinecap={style.cap || "butt"} strokeMiterlimit={10} />;
});

const Words = ({ node, tint }) => {
  const L = node.layout(), x = -node.anchor.x * L.w, y = -node.anchor.y * L.h;
  return L.lines.map((line, i) => (
    <text key={i} x={x + (node.style.align === "center" ? (L.w - L.widths[i]) / 2 : 0)} y={y + L.ascent + L.line * i}
      fontFamily={node.style.fontFamily} fontSize={node.style.fontSize}
      fill={hex(window.S2D.mul(tint, node.style.fill ?? 0))} style={{ whiteSpace: "pre" }}>{line}</text>
  ));
};

// গাছ ঘুরে React উপাদান; opacity প্রতিটি পাতায় গুণ হয় (দল হিসেবে নয়)
function build(node, parent, alpha, tint, defs, key) {
  if (!node.visible || node.isMask) return null;
  const a = alpha * node.alpha;
  if (a <= .001) return null;
  const world = parent.multiply(node.local()), color = window.S2D.mul(tint, node.tint);
  const { Sprite, Graphics, Text } = window.S2D;
  if (node instanceof Sprite && color !== 0xffffff) defs.tints.add(color);   // <defs> আগে লাগে, তাই গাছ ঘোরার সময়েই
  const own = node instanceof Sprite ? <Picture node={node} tint={color} />
    : node instanceof Graphics ? <Shapes node={node} tint={color} />
    : node instanceof Text ? <Words node={node} tint={color} /> : null;
  const kids = node.sortableChildren ? [...node.children].sort((p, q) => p.zIndex - q.zIndex) : node.children;
  const inner = (
    <g transform={matrix(node.local())}>
      {own ? <g opacity={Math.min(1, Math.max(0, a))}>{own}</g> : null}
      {kids.map((c, i) => build(c, world, a, color, defs, i))}
    </g>
  );
  const blur = node.filters?.find(f => f instanceof window.S2D.BlurFilter);
  if (blur) {
    return <g key={key} style={{ filter: `blur(${blur.strength * 1.3}px)` }}>{inner}</g>;
  }
  if (node.mask && node.mask.visible) {
    const id = `mask-${defs.masks.length}`;
    defs.masks.push({ id, d: node.mask.outline(), transform: matrix(parent.inverse().multiply(node.mask.world())) });
    return <g key={key} clipPath={`url(#${id})`}>{inner}</g>;
  }
  return <React.Fragment key={key}>{inner}</React.Fragment>;
}

export const SceneGraph = ({ root, width, height }) => {
  const defs = { tints: new Set(), masks: [] };
  const body = build(root, new DOMMatrix(), 1, 0xffffff, defs, "root");
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ position: "absolute", background: "#000" }}>
      <defs>
        {[...defs.tints].map(t => (
          <filter key={t} id={`tint-${t}`} colorInterpolationFilters="sRGB" x="0" y="0" width="100%" height="100%">
            <feColorMatrix type="matrix" values={`${(t >> 16) / 255} 0 0 0 0  0 ${((t >> 8) & 255) / 255} 0 0 0  0 0 ${(t & 255) / 255} 0 0  0 0 0 1 0`} />
          </filter>
        ))}
        {defs.masks.map(m => <clipPath key={m.id} id={m.id}><path d={m.d} transform={m.transform} /></clipPath>)}
      </defs>
      {body}
    </svg>
  );
};
