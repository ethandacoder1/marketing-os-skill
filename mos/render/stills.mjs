// Cover images: each <section class="still" id="name"> in post/covers.html becomes post/name.jpg at its own size.
// usage: node stills.mjs <playwright-home> <campaign-dir>   Prints the text on each, so it can be claim-checked.
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import path from 'node:path';
const [home, dir] = process.argv.slice(2);
const { chromium } = createRequire(path.join(home, 'package.json'))('playwright');
const root = pathToFileURL(dir + path.sep).href, errors = [];
const b = await chromium.launch({ channel: 'chrome', args: ['--force-color-profile=srgb', '--hide-scrollbars', '--disable-gpu'] });
try {
  const p = await (await b.newContext({ viewport: { width: 1920, height: 1920 }, deviceScaleFactor: 1 })).newPage();
  p.setDefaultTimeout(30000);
  p.on('pageerror', e => errors.push('script: ' + e.message));
  await p.route('**/*', r => { const u = r.request().url(); if (u.startsWith(root) || u.startsWith('data:')) return r.continue(); errors.push('blocked request: ' + u.slice(0, 120)); return r.abort(); });
  await p.goto(root + 'post/covers.html');
  await p.evaluate(async () => { await document.fonts.ready; await Promise.all([...document.images].map(i => i.decode())); });
  const out = {};
  for (const s of await p.locator('.still').all()) {
    const id = await s.getAttribute('id');
    if (!/^[a-z0-9-]+$/.test(id || '')) throw new Error('each .still needs a plain id');
    const cut = await s.evaluate(e => { const r = e.getBoundingClientRect(); return [...e.querySelectorAll('[data-fit]')].filter(x => { const q = x.getBoundingClientRect(); return x.scrollWidth > x.clientWidth + 1 || q.left < r.left || q.right > r.right || q.top < r.top || q.bottom > r.bottom; }).map(x => x.textContent.trim()); });
    if (cut.length) errors.push(`${id}: text cut off: ${cut.join(' | ')}`);
    await s.screenshot({ path: path.join(dir, 'post', id + '.jpg'), type: 'jpeg', quality: 92 });
    out[id] = (await s.innerText()).replace(/\s+/g, ' ').trim();
  }
  if (errors.length) { console.error(errors.join('\n')); process.exitCode = 2; } else console.log(JSON.stringify(out));
} finally { await b.close(); }
