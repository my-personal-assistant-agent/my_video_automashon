import React, { useEffect, useMemo, useState } from "react";
import { AbsoluteFill, Composition, cancelRender, continueRender, delayRender, registerRoot, useCurrentFrame, useVideoConfig } from "remotion";
import { SceneGraph } from "./SceneGraph.jsx";
import { Captions } from "./Captions.jsx";
import { Camera, Enter, Grade, Layers, Particles, Title } from "./Motion.jsx";

// মঞ্চের হিসাবের ফাইলগুলো পরপর <script> হিসেবে (QA-র মাপও এগুলো থেকেই)
const addScript = src => new Promise((res, rej) => {
  const el = document.createElement("script");
  el.src = src;
  el.onload = res;
  el.onerror = () => rej(new Error("স্ক্রিপ্ট পড়া যায়নি: " + src));
  document.head.appendChild(el);
});

const Scene = ({ spec, scripts, font, width, height, step }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const [ready, setReady] = useState(false);
  const [handle] = useState(() => delayRender("মঞ্চ তৈরি", { timeoutInMilliseconds: 120000 }));

  useEffect(() => {
    (async () => {
      window.FRAME = { w: width, h: height };
      window.FONT_URL = font;
      for (const src of scripts) await addScript(src);
      await window.stage.load(spec);
      await document.fonts.ready;
      setReady(true);
    })().catch(cancelRender);
  }, []);
  useEffect(() => { if (ready) continueRender(handle); }, [ready]);

  // এই ফ্রেমের দৃশ্য-কাঠামো সাজানো; নিচের কম্পোনেন্ট সেটাই আঁকে
  const root = useMemo(() => {
    if (!ready) return null;
    window.stage.frame(frame * step);
    return window.stage.root();
  }, [ready, frame]);
  if (!root) return null;

  const m = spec.motion;
  const stage = <SceneGraph root={root} width={width} height={height} />;
  if (!m) return <AbsoluteFill>{stage}</AbsoluteFill>;
  return (
    <AbsoluteFill>
      <Enter kind={m.enter}>
        <Camera kind={m.camera}>{stage}</Camera>
        <Grade kind={m.grade} />
        <Particles kind={m.particles} seed={spec.seed} />
      </Enter>
      <Layers layers={m.layers} />
      <Title text={m.title} />
      <Captions words={spec.words} emphasis={spec.emphasis} kind={m.caption} width={width} height={height}
        start={(spec.lead || 0) + .05} end={Math.max((spec.lead || 0) + .5, spec.speech - .15)} />
    </AbsoluteFill>
  );
};

const metadata = ({ props }) => ({
  durationInFrames: Math.ceil(props.spec.frames / props.step),
  fps: 30 / props.step,
  width: props.width,
  height: props.height,
});

registerRoot(() => (
  <Composition id="Scene" component={Scene} durationInFrames={1} fps={30} width={1080} height={1920}
    defaultProps={{ spec: { frames: 1 }, scripts: [], font: "", width: 1080, height: 1920, step: 1 }}
    calculateMetadata={metadata} />
));
