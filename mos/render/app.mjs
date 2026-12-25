// Signed-in capture of the owner's real app. The owner signs in by hand in a dedicated Chrome profile; this only reuses it.
// Read-only by construction: every request that could change data is aborted before it leaves the machine.
// usage: node app.mjs <playwright-home> <profile-dir> <script.json> <out-dir> <domain,domain> [allow-json] [local-origin]
import { createRequire } from 'node:module';
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';

const [home, profile, file, out, domainList, allowJson, localOrigin] = process.argv.slice(2);
const { chromium } = createRequire(path.join(home, 'package.json'))('playwright');
const S = JSON.parse(readFileSync(file, 'utf8'));
const domains = domainList.split(',').filter(Boolean);
const onDomain = u => { try { const x = new URL(u); return (!!localOrigin && x.origin === localOrigin) || domains.includes(x.hostname) || domains.some(d => x.hostname === 'www.' + d) || (process.env.MOS_CAPTURE_TEST === '1' && x.hostname === '127.0.0.1'); } catch { return false } };
// Refreshing the owner's own login is the single write allowed through.
const REFRESH = /\/auth\/v1\/token\?grant_type=refresh_token/;
const RISKY = /\b(delete|remove|archive|reset|upgrade|subscribe|checkout|purchase|buy|choose (basic|pro)|log ?out|sign ?out|cancel plan|publish|share|invite|generate)\b/i;
const EMAIL = /[\w.+-]+@[\w-]+\.[\w.]+/g;
mkdirSync(out, { recursive: true });
// Exceptions the owner granted: exact URL, POST only. `once` entries work a single time, and only during a step marked allow_once.
const allow = JSON.parse(allowJson || '{}'), allowed = [];
let onceArmed = false, onceUsed = false;
const permitted = u => {
  const bare = u.split(/[?#]/)[0];
  if (u === bare && (allow.always || []).includes(bare)) return true;
  if (u === bare && onceArmed && !onceUsed && (allow.once || []).includes(bare)) { onceUsed = true; return true }
  return false;
};
const blocked = [], shots = [];
const ctx = await chromium.launchPersistentContext(profile, {
  channel: 'chrome', headless: true, serviceWorkers: 'block', viewport: S.viewport || { width: 1280, height: 800 },
  deviceScaleFactor: S.scale || 2, isMobile: !!S.mobile, hasTouch: !!S.mobile, reducedMotion: S.reduced_motion ? 'reduce' : 'no-preference',
});
const pending = []; // burst frames not yet cleared by a privacy check
const fail = async m => { for (const f of pending) rmSync(f, { force: true }); console.error(m); await ctx.close(); process.exit(2); };
await ctx.route('**/*', r => {
  const q = r.request(), m = q.method();
  if (['GET', 'HEAD', 'OPTIONS'].includes(m) || (m === 'POST' && REFRESH.test(q.url()))) return r.continue();
  if (m === 'POST' && permitted(q.url())) { allowed.push(new URL(q.url()).pathname); return r.continue() }
  const u = new URL(q.url());
  blocked.push(`${m} ${u.hostname}${u.pathname}`);
  return r.abort();
});
await ctx.routeWebSocket('**/*', () => {}); // realtime channels are never connected
const page = ctx.pages()[0] || await ctx.newPage();
page.setDefaultTimeout(15000);
page.on('dialog', d => d.dismiss());
const mask = (S.mask || []).join(',');
const target = t => (typeof t === 'string' ? page.locator(t) : t.role ? page.getByRole(t.role, { name: t.name, exact: !!t.exact }) : page.getByText(t.text, { exact: !!t.exact })).filter({ visible: true }).nth(t.nth || 0);
const url = u => new URL(u, S.base).href;
try {
  for (const [i, st] of S.steps.entries()) {
    const at = `step ${i}: `;
    onceArmed = !!st.allow_once;
    if (st.goto !== undefined) {
      if (!onDomain(url(st.goto))) await fail(at + 'address is outside allowed_domains');
      await page.goto(url(st.goto), { waitUntil: 'load' });
      await page.waitForTimeout(S.settle || 2500);
      if (/\/(auth|login|signin|sign-in)(\/|\?|$)/.test(page.url())) await fail(at + 'not signed in: the owner needs to sign in with app-login');
    }
    if (st.wait_for) await target(st.wait_for).waitFor({ timeout: st.timeout || 15000 });
    if (st.click) {
      const el = target(st.click), name = ((await el.getAttribute('aria-label')) || '') + ' ' + (await el.innerText().catch(() => ''));
      if (RISKY.test(name)) await fail(at + `refused to click "${name.trim().slice(0, 50)}"`);
      await el.click();
    }
    if (st.answer) { // plays the deck: finds the question on screen and clicks its known answer
      const seen = (await page.evaluate(() => document.body.innerText)).replace(/\s+/g, ' ');
      // The question is the known text that appears first; an option further down can quote another card's wording.
      const hit = (S.answers || []).filter(([q]) => seen.includes(q)).sort((x, y) => seen.indexOf(x[0]) - seen.indexOf(y[0]))[0];
      const want = hit && (st.answer === 'wrong' ? null : hit[1]);
      const all = page.getByRole('button'), n = await all.count();
      let done = false;
      for (let k = 0; hit && k < n && !done; k++) {
        const b = all.nth(k), t = ((await b.innerText().catch(() => '')) || '').replace(/\s+/g, ' ').trim();
        if (want && t.includes(want) && !RISKY.test(t) && await b.isEnabled()) { await b.click(); done = true }
      }
      if (!done) console.error(at + 'no known answer on screen: ' + seen.slice(0, 160));
      await page.waitForTimeout(st.after ?? 60);
    }
    if (st.match) { // one pair of a matching game: the first known question and answer that are both on the board
      const all = page.getByRole('button'), n = await all.count(), txt = [];
      for (let k = 0; k < n; k++) { const b = all.nth(k); txt.push((await b.isEnabled().catch(() => false)) ? ((await b.innerText().catch(() => '')) || '').split('\n').filter(x => !/^(term|definition)$/i.test(x.trim())).join(' ').trim() : ''); }
      const plain = x => x.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
      for (const [q, a] of S.pairs || []) {
        const i = txt.findIndex(x => x && plain(x).startsWith(plain(q))), j = txt.findIndex((x, k) => k !== i && x && plain(x).startsWith(plain(a)));
        if (i < 0 || j < 0) continue;
        await all.nth(i).click(); await page.waitForTimeout(120);
        if (st.shot) { const f = path.join(out, st.shot + '-a.jpg'); pending.push(f); await page.screenshot({ path: f, type: 'jpeg', quality: 92 }) }
        await all.nth(j).click();
        break;
      }
      await page.waitForTimeout(st.after ?? 60);
    }
    if (st.type) await page.keyboard.type(st.type, { delay: 25 });
    if (st.press) await page.keyboard.press(st.press);
    if (st.scroll) await target(st.scroll).scrollIntoViewIfNeeded();
    await page.waitForTimeout(st.pause ?? 700);
    if (!onDomain(page.url())) await fail(at + 'page left allowed_domains');
    if (st.burst) { // consecutive frames of real motion, privacy-checked by the shot that must follow
      if (!st.shot) await fail(at + 'burst needs a shot name');
      for (let k = 0; k < Math.min(st.burst, 40); k++) { const f = path.join(out, `${st.shot}-b${String(k).padStart(2, '0')}.jpg`); pending.push(f); await page.screenshot({ path: f, type: 'jpeg', quality: 92 }) }
    }
    if (st.shot) {
      if (!/^[a-z0-9-]+$/.test(st.shot)) await fail(at + 'bad shot name');
      const take = async suffix => {
        if (mask) await page.addStyleTag({ content: `${mask}{visibility:hidden!important}` });
        // Status lines and widgets that have no stable selector are hidden by their text. Hiding never adds or changes words.
        for (const t of S.mask_text || []) await page.evaluate(t => {
          const hit = [...document.querySelectorAll('body *')].filter(e => e.textContent.trim().startsWith(t) && e.textContent.length < 170);
          for (const e of hit) (e.closest('button,a') || e).style.setProperty('visibility', 'hidden', 'important');
        }, t);
        // Nothing private may be on screen: addresses, plus whatever the owner listed.
        const text = await page.evaluate(() => [...document.querySelectorAll('input,textarea')].map(e => e.value).join(' ') + ' ' + document.body.innerText);
        const mails = (text.match(EMAIL) || []).filter(e => !domains.some(d => e.toLowerCase().endsWith('@' + d)));
        const priv = (S.private || []).filter(p => text.toLowerCase().includes(p.toLowerCase()));
        if (mails.length || priv.length) await fail(at + `private text on screen: ${mails.length} address(es), ${priv.length} listed term(s)`);
        const f = path.join(out, st.shot + suffix + '.png');
        if (st.clip) await target(st.clip).screenshot({ path: f }); else await page.screenshot({ path: f });
      };
      await take('');
      pending.length = 0;
      const box = st.mark ? await target(st.mark).boundingBox() : null;
      if (S.also_mobile) {
        const y = await page.evaluate(() => scrollY);
        await page.setViewportSize(S.also_mobile);
        await page.evaluate(() => scrollTo(0, 0));
        await page.waitForTimeout(900);
        await take('-m');
        await page.setViewportSize(S.viewport);
        await page.evaluate(y => scrollTo(0, y), y);
        await page.waitForTimeout(500);
      }
      shots.push({ name: st.shot, url: new URL(page.url()).pathname.replace(/[0-9a-f-]{36}/g, ':id'), mark: box });
    }
  }
} catch (e) {
  await page.screenshot({ path: path.join(out, '_failed.png') }).catch(() => {});
  await fail(`capture stopped: ${String(e.message).split('\n')[0]}`);
}
await ctx.close();
const r = { shots, blocked: [...new Set(blocked)], allowed };
writeFileSync(path.join(out, 'capture.json'), JSON.stringify(r, null, 1));
console.log(JSON.stringify({ shots: shots.length, blocked_writes: r.blocked, allowed_writes: allowed }));
