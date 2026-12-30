// ব্যবহার: node render.mjs <jobs.json>   (remotion_render.py চালায়)
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderMedia, selectComposition } from "@remotion/renderer";

const here = path.dirname(fileURLToPath(import.meta.url));
const cfg = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const TYPES = { ".js": "text/javascript", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".ttf": "font/ttf" };

// শুধু তালিকাভুক্ত ফাইলই পরিবেশন হয়
const server = http.createServer((req, res) => {
  const file = cfg.files[decodeURIComponent(req.url.slice(1))];
  if (!file || !fs.existsSync(file)) { res.writeHead(404, { "access-control-allow-origin": "*" }); return res.end(); }
  res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream", "cache-control": "max-age=3600", "access-control-allow-origin": "*" });
  fs.createReadStream(file).pipe(res);
});
await new Promise(done => server.listen(0, "127.0.0.1", done));
const origin = `http://127.0.0.1:${server.address().port}/`;

const browserExecutable = process.env.REMOTION_BROWSER || null;
const concurrency = Number(process.env.REMOTION_CONCURRENCY || 1);   // ১ = ফ্রেম ক্রমানুসারে আঁকা
let failed = false, browser = null;
try {
  const serveUrl = await bundle({ entryPoint: path.join(here, "src", "index.jsx") });
  browser = await openBrowser("chrome", { browserExecutable });
  const began = Date.now();
  for (const job of cfg.jobs) {
    if (Date.now() - began > cfg.budgetMs) { console.log("রেন্ডারের সময়-সীমা শেষ"); process.exitCode = 3; break; }
    const started = Date.now(), part = job.out + ".part.mp4";
    const inputProps = JSON.parse(JSON.stringify({ spec: job.spec, scripts: cfg.scripts.map(s => origin + s), font: origin + "font.ttf",
      width: cfg.width, height: cfg.height, step: cfg.step }).replaceAll(cfg.placeholder, origin));
    try {
      const composition = await selectComposition({ serveUrl, id: "Scene", inputProps, puppeteerInstance: browser, browserExecutable });
      await renderMedia({ serveUrl, composition, inputProps, puppeteerInstance: browser, browserExecutable, concurrency,
        codec: "h264", crf: cfg.crf, x264Preset: cfg.preset, pixelFormat: "yuv420p", colorSpace: "bt709", imageFormat: "jpeg", jpegQuality: 92,
        muted: true, outputLocation: part, timeoutInMilliseconds: 120000 });
      fs.renameSync(part, job.out);
      console.log(`দৃশ্য ${path.basename(job.out)}: ${job.spec.frames} ফ্রেম, ${Math.round((Date.now() - started) / 1000)}s`);
    } catch (e) {
      failed = true;
      console.log("দৃশ্য শ্যুট ব্যর্থ:", String(e.message || e).slice(0, 600));
      fs.writeFileSync(job.out + ".error.json", JSON.stringify({ error: e.name, message: String(e.stack || e) }, null, 2));
      fs.rmSync(part, { force: true });
    }
  }
} finally {
  if (browser) await browser.close({ silent: true });
  server.close();
}
if (failed && !process.exitCode) process.exitCode = 2;
