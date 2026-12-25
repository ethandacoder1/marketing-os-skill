// Opens the owner's public pages the way a phone does, and reports what a visitor and a search engine would get. Never signs in, never writes.
// usage: node visit.mjs <playwright-home> <domain,domain> <url> [url...]   (prints one JSON object per line)
import { createRequire } from 'node:module';
import path from 'node:path';

const [home, domainList, ...urls] = process.argv.slice(2);
const { chromium } = createRequire(path.join(home, 'package.json'))('playwright');
const domains = domainList.split(','), test = process.env.MOS_CAPTURE_TEST === '1';
const own = u => { try { const x = new URL(u); return domains.includes(x.hostname.replace(/^www\./, '')) || (test && x.hostname === '127.0.0.1') } catch { return false } };
const browser = await chromium.launch({ channel: 'chrome', args: ['--disable-gpu'] });
for (const url of urls) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, serviceWorkers: 'block' });
  const page = await ctx.newPage(), errors = [], failed = [];
  let bytes = 0, requests = 0;
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Network.enable');
  cdp.on('Network.loadingFinished', e => { bytes += e.encodedDataLength });
  // A mid-range phone on 4 Mbps. The same idea as Lighthouse's mobile run, but not its score.
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: 4e6 / 8, uploadThroughput: 750e3 / 8 });
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  page.on('pageerror', e => errors.push(String(e.message).slice(0, 140)));
  page.on('dialog', d => d.dismiss());
  page.on('response', r => { if (r.status() >= 400 && own(r.url())) failed.push(`${r.status()} ${new URL(r.url()).pathname}`) });
  await page.route('**/*', r => { // no form, event or analytics write leaves, so an audit never shows up in the owner's own numbers
    requests++;
    return ['GET', 'HEAD', 'OPTIONS'].includes(r.request().method()) ? r.continue() : r.abort();
  });
  await page.addInitScript(() => {
    window.__v = { lcp: 0, cls: 0, tbt: 0, el: '' };
    new PerformanceObserver(l => { for (const e of l.getEntries()) { __v.lcp = e.startTime; __v.el = (e.element?.tagName || '') + ' ' + (e.element?.innerText || e.url || '').slice(0, 60) } }).observe({ type: 'largest-contentful-paint', buffered: true });
    new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) __v.cls += e.value }).observe({ type: 'layout-shift', buffered: true });
    new PerformanceObserver(l => { for (const e of l.getEntries()) __v.tbt += Math.max(0, e.duration - 50) }).observe({ type: 'longtask', buffered: true });
  });
  let out = { url };
  try {
    const r = await page.goto(url, { waitUntil: 'load', timeout: 45000 });
    await page.waitForFunction(() => __v.lcp > 0, null, { timeout: 15000 }).catch(() => {}); // a busy computer paints late
    await page.waitForTimeout(3500);
    if (!own(page.url())) throw new Error('left the site');
    out = { ...out, status: r.status(), final: page.url(), ...await page.evaluate(() => {
      const seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' };
      const named = e => (e.getAttribute('aria-label') || e.getAttribute('title') || e.textContent || e.value || e.querySelector('img[alt]:not([alt=""])')?.alt || e.querySelector('svg title')?.textContent || (e.getAttribute('aria-labelledby') ? 'x' : '') || '').trim();
      return { // clientWidth, not innerWidth: a phone zooms out to fit a page that is too wide, and innerWidth grows with it
        title: document.title, description: document.querySelector('meta[name=description]')?.content || '', h1: [...document.querySelectorAll('h1')].map(e => e.innerText.trim()).slice(0, 5),
        text_chars: document.body.innerText.replace(/\s+/g, ' ').length, canonical: document.querySelector('link[rel=canonical]')?.href || '',
        robots: document.querySelector('meta[name=robots]')?.content || '', sideways_scroll: document.documentElement.scrollWidth > document.documentElement.clientWidth + 2,
        unnamed_controls: [...document.querySelectorAll('a[href],button')].filter(e => seen(e) && !named(e)).length,
        images_without_alt: [...document.images].filter(e => !e.hasAttribute('alt')).length,
        lcp_ms: Math.round(__v.lcp) || null, lcp_element: __v.el, cls: +__v.cls.toFixed(3), blocking_ms: Math.round(__v.tbt),
        links: [...new Set([...document.querySelectorAll('a[href]')].map(a => a.href.split('#')[0]))].filter(h => h.startsWith('http')).slice(0, 400),
      };
    }), kb: Math.round(bytes / 1024), requests, errors: [...new Set(errors)].slice(0, 5), failed: [...new Set(failed)].slice(0, 10) };
    out.links = out.links.filter(own);
  } catch (e) { out.error = String(e.message).split('\n')[0].slice(0, 160) }
  console.log(JSON.stringify(out));
  await ctx.close();
}
await browser.close();
