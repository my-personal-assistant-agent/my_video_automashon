/* দরজা/চেয়ার/টেবিল/কাপ/বই/ফোন কোডেই আঁকা: লাইসেন্স-ঝামেলা নেই, দরজার কবজা ঘোরানো যায়।
   একক = চরিত্রের উচ্চতা (১০০০ একক), উৎস = তলার মাঝখান */
((root) => {
  const V = root.V22 = root.V22 || {};
  const G = () => new PIXI.Graphics(), edge = { width: 8, color: 0x2a1a14 };
  // দরজার পাল্লার জ্যামিতি: open 0..1 → ০..১০০°; মুক্ত কিনার ভেতরে গেলে ছোট দেখায়
  V.doorLeaf = (w, h, open) => {
    const angle = open * Math.PI * 100 / 180, z = w * Math.sin(angle), k = 1600 / (1600 + z), eye = -700;
    return { angle, hinge: -w / 2, free: -w / 2 + w * Math.cos(angle) * k, freeTop: eye + (-h - eye) * k, freeBottom: eye * (1 - k) };
  };
  V.art = (type, size) => {
    const w = size[0] * 1000, h = size[1] * 1000, back = new PIXI.Container(), front = new PIXI.Container();
    if (type === "door") {
      // মাঝের স্তর: দেয়াল (দরজার জায়গা ফাঁকা), ভেতরের ঘর, চৌকাঠ
      const m = 210, top = h + 260;
      back.addChild(G().rect(-w / 2, -h, w, h).fill(0x241914));
      back.addChild(G().poly([-w / 2, 0, -w / 2 + 90, -110, w / 2 - 90, -110, w / 2, 0]).fill(0x4a3326));      // ভেতরের মেঝে
      back.addChild(G().rect(-w / 2 - m, -top, m, top).rect(w / 2, -top, m, top).rect(-w / 2, -top, w, top - h).fill(0xc9a57c));
      back.addChild(G().rect(-w / 2 - m - 25, -top - 40, w + 2 * m + 50, 55).fill(0x8d4f3a).stroke(edge));
      back.addChild(G().rect(-w / 2 - 28, -h - 28, 28, h + 28).rect(w / 2, -h - 28, 28, h + 28).rect(-w / 2 - 28, -h - 28, w + 56, 28).fill(0x6b4428).stroke(edge));
      const leaf = new PIXI.Container(), g = G();
      leaf.addChild(g);
      const update = open => {                       // কবজা বাঁ কিনারে; পাল্লা ভেতরের দিকে ঘোরে (পার্সপেক্টিভসহ)
        const pts = V.doorLeaf(w, h, open);
        const at = (fx, fy) => {                     // পাল্লার ভেতরের (fx, fy) → পর্দার বিন্দু
          const tx = pts.hinge + (pts.free - pts.hinge) * fx, t = -h + (pts.freeTop + h) * fx, bt = pts.freeBottom * fx;
          return [tx, t + (bt - t) * fy];
        };
        const quad = (x0, y0, x1, y1) => [...at(x0, y0), ...at(x1, y0), ...at(x1, y1), ...at(x0, y1)];
        const shade = 1 - .35 * Math.sin(pts.angle);
        const col = c => ((c >> 16) * shade) << 16 | (((c >> 8) & 255) * shade) << 8 | (c & 255) * shade;
        g.clear().poly(quad(0, 0, 1, 1)).fill(col(0xa8683a)).stroke(edge)
          .poly(quad(.14, .09, .86, .42)).poly(quad(.14, .52, .86, .88)).stroke({ width: 7, color: 0x6b4428 })
          .circle(...at(.82, .55), 22 * (1 - .2 * Math.sin(pts.angle))).fill(0xf0c24a).stroke(edge);
      };
      update(0);
      return { back, front: leaf, update };
    }
    const u = v => v * 1000;                          // হাতিয়ার: উৎস = হাতলে (grip), ডানমুখী
    if (type === "rod") {
      back.addChild(G().moveTo(u(-.07), u(.03)).lineTo(u(.6), u(-.28)).stroke({ width: 16, color: 0x8a5a32, cap: "round" }));
      return { back, front };
    }
    if (type === "torch") {
      back.addChild(G().roundRect(u(-.035), u(-.018), u(.14), u(.05), 16).fill(0x3a3f4a).stroke(edge));
      back.addChild(G().moveTo(u(.1), u(0)).lineTo(u(.17), u(.03)).stroke({ width: 16, color: 0xb8bcc4, cap: "round" }));
      return { back, front };
    }
    if (type === "boti") {
      back.addChild(G().rect(u(-.04), u(-.012), u(.08), u(.025)).fill(0x6b4428).stroke(edge)
        .moveTo(u(.04), u(0)).quadraticCurveTo(u(.19), u(.01), u(.16), u(-.06)).stroke({ width: 20, color: 0xc9ced6, cap: "round" }));
      return { back, front };
    }
    if (type === "plate") {
      back.addChild(G().ellipse(0, -h / 2, w / 2, h / 2).fill(0xf4f1ea).stroke(edge).ellipse(0, -h * .8, w * .25, h * .45).fill(0xf7ead0).stroke(edge));
      return { back, front };
    }
    if (type === "water") {
      back.addChild(G().ellipse(0, -h / 2, w / 2, h / 2).fill(0x3f8fc4).stroke(edge).ellipse(-w * .08, -h * .6, w * .25, h * .18).stroke({ width: 7, color: 0xbfe4ff }));
      return { back, front };
    }
    if (type === "joint") {                            // স্ট্যান্ডের ওপর দুই টুকরো লোহা
      back.addChild(G().rect(u(-.13), u(-.39), u(.03), u(.39)).rect(u(.1), u(-.39), u(.03), u(.39)).fill(0x4a4f5a).stroke(edge));
      back.addChild(G().rect(u(-.17), u(-.42), u(.17), u(.05)).fill(0x8d949f).stroke(edge).rect(u(0), u(-.42), u(.17), u(.05)).fill(0x7b828d).stroke(edge));
      return { back, front };
    }
    if (type === "plant") {                          // সামনের স্তর (foreground)
      back.addChild(G().poly([-w * .32, 0, w * .32, 0, w * .45, -h * .3, -w * .45, -h * .3]).fill(0xb65c3c).stroke(edge));
      const leaves = G();
      for (let i = 0; i < 9; i++) {
        const a = -Math.PI / 2 + (i - 4) * .34, r = h * (.62 - Math.abs(i - 4) * .04);
        leaves.ellipse(Math.cos(a) * r * .55, -h * .3 + Math.sin(a) * r * .75, w * .17, h * .17).fill(i % 2 ? 0x3f8a4a : 0x2f7040).stroke(edge);
      }
      back.addChild(leaves);
      return { back, front };
    }
    if (type === "chair") {
      back.addChild(G().roundRect(-w / 2, -h, w, h - 270, 24).fill(0x8a5a32).stroke(edge));
      back.addChild(G().rect(-w / 2 + 15, -270, 36, 270).rect(w / 2 - 51, -270, 36, 270).fill(0x6b4428).stroke(edge));
      back.addChild(G().roundRect(-w / 2 - 12, -295, w + 24, 50, 12).fill(0xb27a45).stroke(edge));
    } else if (type === "table") {
      back.addChild(G().rect(-w / 2 + 30, -h + 30, 40, h - 30).rect(w / 2 - 70, -h + 30, 40, h - 30).fill(0x6b4428).stroke(edge));
      back.addChild(G().roundRect(-w / 2, -h, w, 48, 12).fill(0xb27a45).stroke(edge));
    } else if (type === "cup") {
      back.addChild(G().roundRect(-w / 2, -h, w, h, 12).fill(0xf4f1ea).stroke(edge).circle(w / 2 + 10, -h / 2, 18).stroke(edge));
    } else if (type === "book") {
      back.addChild(G().roundRect(-w / 2, -h, w, h, 6).fill(0x2f6db0).stroke(edge).rect(-w / 2 + 10, -h + 9, w - 20, 8).fill(0xf4f1ea));
    } else if (type === "phone") {
      back.addChild(G().roundRect(-w / 2, -h, w, h, 10).fill(0x20242c).stroke(edge).rect(-w / 2 + 7, -h + 12, w - 14, h - 26).fill(0x6fb6e8));
    }
    return { back, front };
  };
})(typeof window !== "undefined" ? window : globalThis);
