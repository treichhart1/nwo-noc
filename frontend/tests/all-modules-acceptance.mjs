// Every operational workspace of the actual compiled UI against the actual API and a disposable database.
// It opens each workspace and each of its view tabs in both themes and three sizes. No response interception.
import {chromium, expect} from '@playwright/test';
import fs from 'node:fs'; import path from 'node:path'; import crypto from 'node:crypto';
const out = process.env.HEALTH_PREVIEW_OUTPUT, origin = 'http://127.0.0.1:19181';
if (!out) throw new Error('Isolated output required');
const source = fs.readFileSync(new URL('../src/ui/navigation.tsx', import.meta.url), 'utf8');
const nav = [...source.slice(source.indexOf('nav')).matchAll(/\[["'](\w+)["'],\s*["']([^"']+)["']/g)].map(m => [m[1], m[2]]).filter(([id, label], i, all) => /^[A-Z]/.test(label) && all.findIndex(n => n[0] === id) === i);
if (nav.length < 20) throw new Error('Navigation inventory could not be read');
const browser = await chromium.launch({headless: true, ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ? {executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE} : {})});
const sizes = {desktop: {width: 1440, height: 1000}, tablet: {width: 820, height: 1180}, mobile: {width: 390, height: 844}};
const problems = [], modules = {}, images = []; let controls = 0;
const api = await browser.newContext(), login = await api.request.post(origin + '/api/auth/login', {form: {username: 'admin', password: process.env.ADMIN_PASSWORD}});
expect(login.status()).toBe(200); const token = (await login.json()).access_token;

async function pass(theme, size) {
  const context = await browser.newContext({viewport: sizes[size], deviceScaleFactor: size === 'desktop' && theme === 'dark' ? 2 : 1}), page = await context.newPage();
  let where = 'start', limited = false; const report = (kind, detail) => problems.push({where, theme, size, kind, detail: String(detail).slice(0, 200)});
  page.on('pageerror', e => report('exception', e.message));
  page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) report('console', m.text()); });
  const open = new Set(); page.on('request', r => open.add(r)); for (const e of ['requestfinished', 'requestfailed']) page.on(e, r => open.delete(r));
  page.on('request', r => { if (!r.url().startsWith(origin) && !/^(data|blob):/.test(r.url())) report('external', new URL(r.url()).host); });
  // A workspace may be told that something is not configured. It must never ask for something broken.
  page.on('response', r => { if (r.status() === 429) limited = true; if (r.url().startsWith(origin + '/api/') && (r.status() >= 500 || [400, 404, 405, 422].includes(r.status()))) report('api', r.status() + ' ' + r.request().method() + ' ' + new URL(r.url()).pathname); });
  await context.addInitScript(([t, v]) => { localStorage.setItem('nwo_token', t); localStorage.setItem('noc.ui.theme', JSON.stringify(v)); }, [token, theme]);
  const settle = async () => {
    await page.waitForLoadState('networkidle', {timeout: 20000}).catch(() => report('settle', 'open: ' + [...open].map(r => new URL(r.url()).pathname)));
    await expect(page.getByRole('status').filter({hasText: /^Loading/})).toHaveCount(0, {timeout: 20000}).catch(() => report('loading', 'still loading after 20 s'));
    const excess = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth); if (excess > 0) report('overflow', excess + ' px');
    for (const text of ['undefined', 'NaN', '[object Object]', 'Invalid Date'])
      if (await page.locator('#noc-main').evaluate((m, t) => new RegExp('(^|[^A-Za-z])' + t.replace(/[[\]]/g, '\\$&') + '($|[^A-Za-z])').test(m.innerText), text)) report('text', text);
  };
  // Open every collapsed section, then look for controls that cannot do anything or cannot be named.
  const inspect = async () => {
    await main().evaluate(m => m.querySelectorAll('details').forEach(d => { d.open = true; })); await settle();
    const found = await main().evaluate(m => {
      const own = n => n[Object.keys(n).find(k => k.startsWith('__reactProps$'))] || {}, shown = n => n.getClientRects().length > 0, dead = [], unnamed = [], cut = [];
      const label = n => (n.getAttribute('aria-label') || n.innerText || n.title || '').trim();
      for (const b of m.querySelectorAll('button')) {
        if (!shown(b)) continue; if (!label(b)) unnamed.push('button'); const p = own(b), form = b.closest('form');
        const works = b.disabled || p.onClick || p.onMouseDown || p.onKeyDown || (form && b.type === 'submit' && own(form).onSubmit); if (!works) dead.push(label(b).slice(0, 60));
      }
      for (const a of m.querySelectorAll('a')) if (shown(a) && !a.closest('.leaflet-control') /* Leaflet binds its own listeners */ && !own(a).onClick && [null, '', '#'].includes(a.getAttribute('href'))) dead.push('link ' + label(a).slice(0, 60));
      for (const f of m.querySelectorAll('input:not([type=hidden]),select,textarea')) if (shown(f) && !f.labels?.length && !f.getAttribute('aria-label') && !f.getAttribute('aria-labelledby')) unnamed.push(f.tagName.toLowerCase() + ' ' + (f.name || f.placeholder || f.type));
      // Content past the viewport that no scrolling ancestor can reveal.
      for (const n of m.querySelectorAll('button,input,select,textarea,td,th')) { const r = n.getBoundingClientRect(); if (!r.width || r.right <= innerWidth + 1) continue; let p = n.parentElement; while (p && p !== document.body && !/auto|scroll/.test(getComputedStyle(p).overflowX)) p = p.parentElement; if (!p || p === document.body) cut.push(label(n).slice(0, 40) || n.tagName); }
      // A heading narrower than one of its ordinary words is broken in the middle of that word.
      const pen = document.createElement('canvas').getContext('2d'), broken = [];
      for (const n of m.querySelectorAll('h1,h2,h3,h4,strong,b')) { if (!shown(n) || n.children.length) continue; const s = getComputedStyle(n), block = /inline/.test(s.display) ? n.parentElement : n; pen.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
        for (const w of n.innerText.split(/\s+/)) if (/^[A-Za-z]{4,20}$/.test(w) && pen.measureText(w).width > block.getBoundingClientRect().width + 2) broken.push(w); }
      return {dead, unnamed, cut, broken, buttons: m.querySelectorAll('button').length};
    });
    controls += found.buttons; for (const kind of ['dead', 'unnamed', 'cut', 'broken']) for (const d of found[kind]) report(kind, d);
  };
  const main = () => page.locator('#noc-main');
  for (const [id, label] of nav) {
    // One user in three parallel views can exceed the real per-minute request budget. Wait for it; never accept a refused page.
    for (let attempt = 0; attempt < 5; attempt++) {
      where = id; limited = false; await page.goto(origin + '/?workspace=' + id); await expect(page.locator('.noc-workspace')).toBeVisible({timeout: 20000}); await settle();
      if (!limited) break; await page.waitForTimeout(60500 - Date.now() % 60000);
    }
    if (limited) report('limited', 'request budget never recovered');
    const area = main();
    // The shell draws the title and footer even when the workspace itself is missing, so measure what is left.
    const body = await area.evaluate(m => { const c = m.cloneNode(true); c.querySelectorAll('.noc-page-heading,footer').forEach(n => n.remove()); return c.textContent.trim().length; });
    if (body < 40) report('empty', 'workspace has no content of its own');
    await inspect();
    // Views only: tabs and pressed-state selectors. Actions that write are covered by their own acceptance.
    const tabs = area.locator('[role=tab],nav button,button[aria-pressed]'), total = Math.min(await tabs.count(), 24), seen = [];
    if (size === 'desktop' && theme === 'dark') { const file = 'module-' + id + '.png'; await page.screenshot({path: path.join(out, file)}); images.push(file); }
    for (let i = 0; i < total; i++) {
      const tab = tabs.nth(i); if (!await tab.isVisible().catch(() => false) || !await tab.isEnabled()) continue;
      const name = (await tab.innerText()).trim(); if (!name || seen.includes(name)) continue; seen.push(name); where = id + ' / ' + name;
      await tab.click({timeout: 5000}).catch(e => report('click', e.message.split('\n')[0])); await settle(); await inspect();
    }
    if (await area.getByText(/request budget exceeded/).count()) report('limited', 'a view was refused by the request budget');
    const entry = modules[id] ??= {label, views: [], checked: []}; entry.checked.push(theme + '-' + size); for (const s of seen) if (!entry.views.includes(s)) entry.views.push(s);
  }
  await context.close();
}
try {
  const passes = ['dark', 'light'].flatMap(t => Object.keys(sizes).map(s => [t, s]));
  for (let i = 0; i < passes.length; i += 3) await Promise.all(passes.slice(i, i + 3).map(p => pass(...p)));
  const unique = [...new Map(problems.map(p => [p.where + p.kind + p.detail, p])).values()];
  fs.writeFileSync(path.join(out, 'all-modules-acceptance.json'), JSON.stringify({status: unique.length ? 'FAIL' : 'PASS', workspaces: nav.length, control_inspections: controls, views: Object.values(modules).reduce((n, m) => n + m.views.length, 0),
    themes: ['dark', 'light'], sizes, modules, problems: unique, actual_compiled_application: true, disposable_postgresql: true, response_interception: false, synthetic_only: true, live_hardware_certified: false}, null, 2) + '\n');
  fs.writeFileSync(path.join(out, 'SHA256SUMS.txt'), images.map(i => crypto.createHash('sha256').update(fs.readFileSync(path.join(out, i))).digest('hex') + '  ' + i).join('\n') + '\n');
  if (unique.length) throw new Error(unique.length + ' GUI problems: ' + JSON.stringify(unique.slice(0, 20)));
} finally { await browser.close(); }
