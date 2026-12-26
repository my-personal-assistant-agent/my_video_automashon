/* দরজা/চেয়ার/টেবিল/কাপ/বই/ফোন কোডেই আঁকা: লাইসেন্স-ঝামেলা নেই, দরজার কবজা ঘোরানো যায়।
   একক = চরিত্রের উচ্চতা (১০০০ একক), উৎস = তলার মাঝখান */
((root) => {
  const V = root.V22 = root.V22 || {};
  const G = () => new PIXI.Graphics(), edge = { width: 8, color: 0x2a1a14 };
  V.art = (type, size) => {
    const w = size[0] * 1000, h = size[1] * 1000, back = new PIXI.Container(), front = new PIXI.Container();
    if (type === "door") {
      back.addChild(G().rect(-w / 2, -h, w, h).fill(0x1d1410));                                   // ভেতরের অন্ধকার
      back.addChild(G().rect(-w / 2 - 30, -h - 30, 30, h + 30).rect(w / 2, -h - 30, 30, h + 30).rect(-w / 2 - 30, -h - 30, w + 60, 30).fill(0x6b4428).stroke(edge));
      const leaf = G().rect(0, -h, w, h).fill(0xa8683a).stroke(edge)
        .rect(w * .14, -h * .9, w * .72, h * .34).rect(w * .14, -h * .48, w * .72, h * .34).stroke({ width: 7, color: 0x6b4428 })
        .circle(w * (.5 + .17 / size[0]), -500, 22).fill(0xf0c24a).stroke(edge);
      leaf.position.x = -w / 2;                                                                    // কবজা বাঁ পাশে
      back.addChild(leaf);
      return { back, front: null, leaf };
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
