// Deterministic renderer: film.html exposes async READY and seek(t). Frames depend on t alone.
// usage: node render.mjs <playwright-home> <dir> <html-motion|carousel> <w> <h> <fps> <count>
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, rmSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const [home, dir, mode, W, H, FPS, N] = process.argv.slice(2);
const w = +W, h = +H, fps = +FPS, n = +N, out = path.join(dir, 'out');
const { chromium } = createRequire(path.join(home, 'package.json'))('playwright');
mkdirSync(out, { recursive: true });
const root = pathToFileURL(dir + path.sep).href;
const errors = [];
let browser, page;
// A fresh browser is opened at the start, and again whenever a frame hangs. Frames are pure functions of t, so a retry is identical.
const open = async () => {
  if (browser) await Promise.race([browser.close().catch(() => {}), new Promise(r => setTimeout(r, 5000))]);
  browser = await chromium.launch({ channel: 'chrome', args: ['--force-color-profile=srgb', '--hide-scrollbars', '--disable-gpu'] });
  page = await (await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 })).newPage();
  page.setDefaultTimeout(30000);
  page.on('pageerror', e => errors.push('script: ' + e.message));
  // Local files from this campaign only. Anything else, including the network, is an error.
  await page.route('**/*', r => {
    const u = r.request().url();
    if (u.startsWith(root) || u.startsWith('data:')) return r.continue();
    errors.push('blocked request: ' + u.slice(0, 120));
    return r.abort();
  });
  await page.goto(pathToFileURL(path.join(dir, 'film.html')).href);
  await page.evaluate(async () => { await document.fonts.ready; for (const i of document.images) i.decoding = 'sync'; await window.READY; });
};
await open();

const shot = async (t, type = 'jpeg') => {
  for (let k = 0; ; k++) {
    try {
      await page.evaluate(async x => { // images decode synchronously (see open), so one painted frame is a complete one
        window.seek(x);
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
      }, t);
      return await page.screenshot({ type, timeout: 12000, ...(type === 'jpeg' ? { quality: 95 } : {}) });
    } catch (e) {
      if (k === 2) { rmSync(path.join(out, 'final.mp4'), { force: true }); console.error(`frame at ${t.toFixed(2)}s failed three times: ${String(e.message).slice(0, 90)}`); process.exit(3); }
      await open();
    }
  }
};
// Text that spills out of a [data-fit] box or past the safe area is a layout failure, not a style choice.
const overflow = () => page.evaluate(([w, h]) => [...document.querySelectorAll('[data-fit]')].filter(e => {
  let o = 1; for (let x = e; x; x = x.parentElement) o *= +getComputedStyle(x).opacity;
  if (o < 0.5) return false;
  const r = e.getBoundingClientRect();
  return e.scrollWidth > e.clientWidth + 2 || r.left < w * 0.03 || r.right > w * 0.97 || r.top < h * 0.04 || r.bottom > h * 0.96;
}).map(e => e.textContent.trim().slice(0, 40)), [w, h]);

// Every phrase on screen must come from the claim-checked spec. The film file cannot add its own copy.
const spec = JSON.parse(readFileSync(path.join(dir, 'scene.json'), 'utf8'));
const norm = s => s.toLowerCase().replace(/[^\p{L}\p{N}%$€£#+]+/gu, ' ').trim();
const approved = [...spec.shots.map(x => x.text || ''), ...spec.shots.map(x => x.kicker || ''), ...(spec.audio?.lines || []).map(x => x.text), spec.brand || spec.business_id];
const hay = approved.map(x => ` ${norm(x)} `);
const phrases = await page.evaluate(() => {
  const out = [...document.querySelectorAll('[data-fit]')].map(e => e.textContent);
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) if (n.data.trim() && !n.parentElement.closest('[data-fit],script,style')) out.push(n.data);
  for (const e of document.querySelectorAll('*')) for (const p of ['::before', '::after']) { const c = getComputedStyle(e, p).content; if (c && !['none', 'normal', '""'].includes(c)) out.push(c) }
  return out;
});
for (const p of phrases) {
  const x = norm(p);
  if (x && !/^\d+ \d+$/.test(x) && !hay.some(h => h.includes(` ${x} `))) errors.push('text not in scene.json: ' + p.trim().slice(0, 60));
}

const md5 =b => createHash('md5').update(b).digest('hex');
const mid = mode === 'carousel' ? 0 : (n / fps) * 0.37;
const a = md5(await shot(mid)); await shot(0); await shot(mode === 'carousel' ? n - 1 : n / fps * 0.9);
if (md5(await shot(mid)) !== a) errors.push('seek is not deterministic');

if (mode === 'carousel') {
  for (const f of readdirSync(out)) if (/^slide-\d+\.png$/.test(f)) rmSync(path.join(out, f));
  const { writeFileSync } = await import('node:fs');
  for (let i = 0; i < n; i++) {
    writeFileSync(path.join(out, `slide-${String(i + 1).padStart(2, '0')}.png`), await shot(i, 'png'));
    for (const t of await overflow()) errors.push(`slide ${i + 1} overflow: ${t}`);
  }
} else {
  const wav = path.join(dir, 'audio.wav');
  if (!existsSync(wav)) errors.push('audio.wav missing');
  else {
    const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', String(fps), '-i', '-', '-i', wav,
      '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-af', 'loudnorm=I=-15:TP=-1.5:LRA=9', '-ar', '48000',
      '-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
      '-c:a', 'aac', '-b:a', '192k', '-t', String(n / fps), '-movflags', '+faststart', path.join(out, 'final.mp4')], { stdio: ['pipe', 'inherit', 'inherit'] });
    const done = new Promise((ok, no) => ff.on('close', c => c ? no(new Error('ffmpeg exit ' + c)) : ok()));
    for (let i = 0; i < n; i++) {
      const b = await shot(i / fps);
      if (!ff.stdin.write(b)) await new Promise(r => ff.stdin.once('drain', r));
      if (i % Math.round(fps / 2) === 0) for (const t of await overflow()) errors.push(`${(i / fps).toFixed(1)}s overflow: ${t}`);
    }
    ff.stdin.end(); await done;
  }
}
await browser.close();
if (errors.length) { console.error([...new Set(errors)].slice(0, 12).join('\n')); rmSync(path.join(out, 'final.mp4'), { force: true }); process.exit(2); }
console.log(`rendered ${n} frames`);
