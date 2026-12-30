/* মঞ্চের দৃশ্য-কাঠামো (scene graph): কে কোথায়, কত বড়, কী আকৃতি। এখানে কিছু আঁকা হয় না —
   আঁকে React কম্পোনেন্ট (remotion/src/SceneGraph.jsx)। stage.js / effects.js / object_art.js এই কাঠামো সাজায়। */
((root) => {
  class Point {
    constructor(x = 0, y = 0) { this.x = x; this.y = y; }
    set(x = 0, y = x) { this.x = x; this.y = y; }
    copyFrom(p) { this.x = p.x; this.y = p.y; }
  }

  class Container {
    constructor() {
      this.position = new Point(); this.scale = new Point(1, 1); this.pivot = new Point();
      this.rotation = 0; this.alpha = 1; this.visible = true; this.zIndex = 0; this.tint = 0xffffff;
      this.sortableChildren = false; this.children = []; this.parent = null;
      this.filters = null; this.isMask = false; this._mask = null;
    }
    get x() { return this.position.x; }  set x(v) { this.position.x = v; }
    get y() { return this.position.y; }  set y(v) { this.position.y = v; }
    get mask() { return this._mask; }
    set mask(m) {
      if (this._mask) this._mask.isMask = false;
      this._mask = m;
      if (m) m.isMask = true;
    }
    addChild(...list) {
      for (const c of list) {
        if (c.parent) c.parent.children.splice(c.parent.children.indexOf(c), 1);
        c.parent = this;
        this.children.push(c);
      }
      return list[0];
    }
    local() {
      return new DOMMatrix().translateSelf(this.x, this.y).rotateSelf(this.rotation * 180 / Math.PI)
        .scaleSelf(this.scale.x, this.scale.y).translateSelf(-this.pivot.x, -this.pivot.y);
    }
    world() { return this.parent ? this.parent.world().multiply(this.local()) : this.local(); }
  }

  const mul = (a, b) => a === 0xffffff ? b : b === 0xffffff ? a :
    (Math.round((a >> 16) * (b >> 16) / 255) << 16) | (Math.round(((a >> 8) & 255) * ((b >> 8) & 255) / 255) << 8) | Math.round((a & 255) * (b & 255) / 255);
  // ---------------- ছবি ----------------
  class Texture {
    constructor(source, x = 0, y = 0, w = source.naturalWidth || source.width, h = source.naturalHeight || source.height) {
      Object.assign(this, { source, sx: x, sy: y, width: w, height: h });
    }
    static from(source) { return new Texture(source); }
    get href() { return this._href || (this._href = this.source.src || this.source.toDataURL("image/png")); }
  }

  const Assets = {
    cache: new Map(),
    load(url) {
      if (!this.cache.has(url)) {
        this.cache.set(url, new Promise((res, rej) => {
          const img = new Image();
          img.crossOrigin = "anonymous";
          img.onload = () => res(new Texture(img));
          img.onerror = () => rej(new Error("ছবি পড়া যায়নি: " + url));
          img.src = url;
        }));
      }
      return this.cache.get(url);
    },
  };

  class Spritesheet {                                 // TexturePacker JSON Hash
    constructor(texture, data) { this.texture = texture; this.data = data; this.textures = {}; }
    async parse() {
      for (const [name, { frame: f }] of Object.entries(this.data.frames))
        this.textures[name] = new Texture(this.texture.source, f.x, f.y, f.w, f.h);
    }
  }

  class Sprite extends Container {
    constructor(texture) { super(); this.texture = texture; this.anchor = new Point(); this.blendMode = "normal"; }
    get width() { return Math.abs(this.scale.x) * this.texture.width; }  set width(v) { this.scale.x = v / this.texture.width; }
    get height() { return Math.abs(this.scale.y) * this.texture.height; }  set height(v) { this.scale.y = v / this.texture.height; }
  }

  // ---------------- আকৃতি (SVG path) ----------------
  const styleOf = s => typeof s === "number" ? { color: s } : s;
  const oval = (x, y, rx, ry) => `M${x + rx} ${y}A${rx} ${ry} 0 1 1 ${x - rx} ${y}A${rx} ${ry} 0 1 1 ${x + rx} ${y}Z`;

  class Graphics extends Container {
    constructor() { super(); this.clear(); }
    clear() { this.ops = []; this.path = []; this.used = false; return this; }
    add(d) {
      if (this.used) { this.path = []; this.used = false; }
      this.path.push(d);
      return this;
    }
    rect(x, y, w, h) { return this.add(`M${x} ${y}h${w}v${h}h${-w}Z`); }
    roundRect(x, y, w, h, radius) {
      const r = Math.max(0, Math.min(radius, w / 2, h / 2));
      return this.add(`M${x + r} ${y}h${w - 2 * r}a${r} ${r} 0 0 1 ${r} ${r}v${h - 2 * r}a${r} ${r} 0 0 1 ${-r} ${r}` +
        `h${2 * r - w}a${r} ${r} 0 0 1 ${-r} ${-r}v${2 * r - h}a${r} ${r} 0 0 1 ${r} ${-r}Z`);
    }
    ellipse(x, y, rx, ry) { return this.add(oval(x, y, Math.abs(rx), Math.abs(ry))); }
    circle(x, y, r) { return this.ellipse(x, y, r, r); }
    poly(p) {
      let d = `M${p[0]} ${p[1]}`;
      for (let i = 2; i < p.length; i += 2) d += `L${p[i]} ${p[i + 1]}`;
      return this.add(d + "Z");
    }
    star(x, y, points, radius, inner = radius / 2) {
      const p = [];
      for (let i = 0; i < points * 2; i++) {
        const r = i % 2 ? inner : radius, a = -Math.PI / 2 + i * Math.PI / points;
        p.push(x + Math.cos(a) * r, y + Math.sin(a) * r);
      }
      return this.poly(p);
    }
    moveTo(x, y) { return this.add(`M${x} ${y}`); }
    lineTo(x, y) { return this.add(`L${x} ${y}`); }
    quadraticCurveTo(cx, cy, x, y) { return this.add(`Q${cx} ${cy} ${x} ${y}`); }
    fill(style) { this.ops.push({ kind: "fill", path: this.path, style: styleOf(style) }); this.used = true; return this; }
    stroke(style) { this.ops.push({ kind: "stroke", path: this.path, style: styleOf(style) }); this.used = true; return this; }
    outline() { return this.ops.filter(op => op.kind === "fill").map(op => op.path.join("")).join(""); }
  }

  // ---------------- লেখা ----------------
  const ruler = document.createElement("canvas").getContext("2d");

  class Text extends Container {
    constructor({ text = "", style = {} }) { super(); this.text = text; this.style = style; this.anchor = new Point(); }
    font() { return `${this.style.fontSize || 26}px ${this.style.fontFamily || "sans-serif"}`; }
    layout() {
      const key = this.text + "|" + this.font() + "|" + document.fonts.status;
      if (this.memo?.key === key) return this.memo;
      ruler.font = this.font();
      const m = ruler.measureText("|ÉqÅM"), ascent = m.actualBoundingBoxAscent, line = ascent + m.actualBoundingBoxDescent;
      let lines = String(this.text).split("\n");
      if (this.style.wordWrap) {
        lines = lines.flatMap(row => {
          const out = [];
          let cur = "";
          for (const word of row.split(" ")) {
            const next = cur ? cur + " " + word : word;
            if (cur && ruler.measureText(next).width > this.style.wordWrapWidth) { out.push(cur); cur = word; }
            else cur = next;
          }
          out.push(cur);
          return out;
        });
      }
      const widths = lines.map(l => ruler.measureText(l).width);
      return this.memo = { key, lines, widths, ascent, line, w: Math.max(0, ...widths), h: line * lines.length };
    }
    get width() { return this.layout().w * Math.abs(this.scale.x); }
    get height() { return this.layout().h * Math.abs(this.scale.y); }
  }

  class BlurFilter { constructor({ strength = 8 } = {}) { this.strength = strength; } }

  class Application {                                  // শুধু মূল গাছ; render() বলে কিছু আঁকার নেই
    async init() { this.stage = new Container(); }
    render() {}
  }

  root.S2D = { mul, Application, Container, Sprite, Graphics, Text, Texture, Spritesheet, Assets, BlurFilter };
})(window);
