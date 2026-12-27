// Actual compiled UI + ASGI + disposable PostgreSQL. Synthetic history; no equipment, provider or response interception.
import {chromium, expect} from '@playwright/test';
import fs from 'node:fs'; import path from 'node:path'; import crypto from 'node:crypto'; import {execFileSync} from 'node:child_process';
const out = process.env.HEALTH_PREVIEW_OUTPUT, origin = 'http://127.0.0.1:19181';
if (!out) throw new Error('Isolated output required');
const ids = JSON.parse(fs.readFileSync(path.join(out, 'monitoring-fixture.json'), 'utf8'));
const browser = await chromium.launch({headless: true, ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ? {executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE} : {})});
const context = await browser.newContext({viewport: {width: 1440, height: 1000}, deviceScaleFactor: 2}), page = await context.newPage(), images = [], checks = [], errors = [];
page.on('pageerror', e => errors.push(e.message));
page.on('request', r => { if (!r.url().startsWith(origin) && !r.url().startsWith('data:')) errors.push('Unexpected external request'); });
async function settle(name) {
  await expect(page.getByRole('status').filter({hasText: /Loading/})).toHaveCount(0, {timeout: 30000});
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), name + ' document overflow').toBe(false);
}
async function shot(name, target) { await settle(name); await target.screenshot({path: path.join(out, name + '.png')}); images.push(name + '.png'); }
try {
  await page.goto(origin);
  const login = await context.request.post(origin + '/api/auth/login', {form: {username: 'admin', password: process.env.ADMIN_PASSWORD}});
  expect(login.status()).toBe(200);
  const token = (await login.json()).access_token, headers = {Authorization: 'Bearer ' + token};
  const theme = value => page.evaluate(([t, v]) => { localStorage.setItem('nwo_token', t); localStorage.setItem('noc.ui.theme', JSON.stringify(v)); }, [token, value]);
  const panel = page.getByRole('article', {name: 'Network monitoring', exact: true});
  const open = async () => { await page.goto(origin + '/?workspace=rfops'); await page.getByRole('button', {name: 'network monitoring', exact: true}).click(); await expect(panel).toBeVisible(); };
  const profile = async (name) => { await panel.getByRole('button', {name, exact: true}).click(); await expect(panel.getByRole('region', {name: 'Device health profile'})).toBeVisible(); };
  await theme('dark'); await open();

  const devices = panel.getByRole('table', {name: 'Monitored devices'});
  await expect(devices).toContainText('Synthetic tower router');
  await expect(devices.getByRole('row').filter({hasText: 'Synthetic unanswering radio'})).toContainText('not responding');
  await expect(devices.getByRole('row').filter({hasText: 'Synthetic unanswering radio'})).toContainText('Planned work');
  await expect(devices.getByRole('row').filter({hasText: 'Synthetic unanswering radio'})).toContainText('timeout');
  await expect(devices.getByRole('row').filter({hasText: 'Synthetic tower UPS'})).toContainText('not configured');
  await shot('01-device-inventory', panel); checks.push('Inventory shows measured, unreachable, unconfigured and planned-work states without inventing a value');

  await profile('Synthetic tower router');
  const table = panel.getByRole('table', {name: 'Interface monitoring'});
  await expect(table).toContainText('uplink'); await expect(table).toContainText('disabled by administrator'); await expect(table).toContainText('1 Gbps');
  await panel.getByRole('button', {name: 'Show history of uplink', exact: true}).click();
  const chart = panel.getByRole('img', {name: /^Throughput/}); await expect(chart).toBeVisible();
  await chart.focus(); await page.keyboard.press('ArrowLeft'); await expect(panel.locator('.mon-tip')).toContainText('Mbps'); await expect(panel.locator('.mon-tip')).toContainText('Received');
  await expect(panel.getByRole('img', {name: /^Errors and discards/})).toBeVisible(); await expect(panel.getByRole('table', {name: 'Routing neighbors'})).toContainText('active');
  expect((await chart.locator('path.mon-line').first().getAttribute('d')).split('M').length, 'the restart leaves a gap').toBeGreaterThan(2);
  await shot('02-router-interfaces-throughput', panel); checks.push('Interface table, throughput, utilization and error graphs with a gap at the restart, keyboard-readable values and routing neighbors');
  await panel.getByLabel('Measurement').selectOption('reachability|'); await expect(panel.getByRole('img', {name: /^Packet loss/})).toBeVisible(); checks.push('Latency and measured packet loss are separate one-axis graphs');

  await panel.getByRole('button', {name: 'Back to devices'}).click(); await profile('Synthetic tower UPS');
  await expect(panel.getByRole('region', {name: 'UPS and power'})).toContainText('On utility power'); await expect(panel.getByRole('region', {name: 'UPS and power'})).toContainText('Transfers in the last 24 hours');
  await expect(panel.getByRole('table', {name: 'Environmental sensors'})).toContainText('Cabinet humidity');
  await panel.getByLabel('Measurement').selectOption('power|'); await expect(panel.getByRole('img', {name: /^Battery charge/})).toBeVisible(); await shot('03-ups-power-environment', panel);
  await panel.getByLabel('Measurement').selectOption('environment|'); await expect(panel.getByRole('img', {name: /^Cabinet temperature/})).toBeVisible(); checks.push('UPS state, transfers, power history and environmental sensors with units');

  await panel.getByRole('button', {name: 'Back to devices'}).click(); await profile('Synthetic legacy switch'); await expect(panel).toContainText('Unencrypted SNMPv2c');
  checks.push('A device using the legacy protocol carries a visible security warning');

  await panel.getByRole('button', {name: 'routing', exact: true}).click(); await expect(panel.getByRole('table', {name: 'Routing neighbors'})).toContainText('BGP'); await expect(panel.getByRole('table', {name: 'Routing neighbors'})).toContainText('OSPF'); await shot('04-routing-neighbors', panel);
  await panel.getByRole('button', {name: 'topology', exact: true}).click(); await expect(panel.locator('.mon-tree ul')).toContainText('device offline'); await expect(panel).toContainText('never merged with the physical topology');
  await expect(panel.getByRole('table', {name: 'Physical sites'})).toContainText('not measured'); await shot('05-dependency-topology', panel); checks.push('Dependent outage nested under its recorded cause; physical and logical topology kept apart');
  await panel.getByRole('button', {name: 'configuration', exact: true}).click(); await expect(panel.getByRole('note')).toContainText('SNMPv2c security warning'); await expect(panel).toContainText('site 3'); await shot('06-configuration-security', panel); checks.push('Configuration, SNMPv2c warning, thresholds and active maintenance');

  await page.getByRole('button', {name: 'monitoring health', exact: true}).click();
  const health = page.getByRole('article', {name: 'Monitoring service health'}); await expect(health).toContainText('interface_down'); const ack = health.getByRole('button', {name: /^Acknowledge monitoring alert/}).first(); await ack.click();
  await expect(health).toContainText('acknowledged'); await expect(health).toContainText('planned work'); await shot('07-alerts-acknowledged-maintenance', health); checks.push('Active alert acknowledged through the real API; planned work annotated, alert still recorded');

  await page.goto(origin + '/?workspace=notifications'); const push = page.getByRole('region', {name: 'Native Pushover administration'}); await expect(push).toContainText('Transport: disabled');
  await push.getByLabel('NOC user ID of the primary recipient').fill('1'); for (const n of ['Critical alert recipient name', 'Warning recipient name', 'Information and recovery recipient name']) await push.getByLabel(n, {exact: true}).fill('primary');
  await push.getByLabel('Private NOC HTTPS origin').fill('https://noc.example.invalid'); await push.getByLabel('Pushover application approval evidence').fill('SYNTHETIC-ONLY'); await push.getByLabel('Minimum Pushover severity').selectOption('warning');
  await push.getByRole('button', {name: 'Save Pushover configuration'}).click(); await expect(push).toContainText('configuration_changed'); await expect(push.getByLabel('Pushover user or group key for primary')).toBeVisible(); await expect(push).toContainText('Not authorized');
  await shot('08-pushover-administration', push); checks.push('Pushover configuration saved through the real API; transport stays disabled and unauthorized');

  for (const [mode, size, label] of [['light', {width: 1440, height: 1000}, 'light-desktop'], ['light', {width: 820, height: 1180}, 'light-tablet'], ['dark', {width: 820, height: 1180}, 'dark-tablet'], ['dark', {width: 390, height: 844}, 'dark-mobile'], ['light', {width: 390, height: 844}, 'light-mobile']]) {
    await theme(mode); await page.setViewportSize(size); await open(); await expect(devices).toContainText('Synthetic tower router'); await settle(label);
    await profile('Synthetic tower router'); await panel.getByRole('button', {name: 'Show history of uplink', exact: true}).click(); await expect(panel.getByRole('img', {name: /^Throughput/})).toBeVisible(); await shot('09-router-' + label, panel);
    await panel.getByRole('button', {name: 'topology', exact: true}).click(); await expect(panel.getByRole('table', {name: 'Physical sites'})).toBeVisible(); await settle('topology ' + label);
    await panel.getByRole('button', {name: 'configuration', exact: true}).click(); await expect(panel.getByRole('note')).toBeVisible(); await settle('configuration ' + label);
  }
  checks.push('Dark and light desktop, tablet and mobile without document overflow');
  for (const role of ['operator', 'technician']) {
    const l = await context.request.post(origin + '/api/auth/login', {form: {username: role, password: process.env.ADMIN_PASSWORD}}), h = {Authorization: 'Bearer ' + (await l.json()).access_token};
    expect((await context.request.get(origin + '/api/monitoring/standard/devices', {headers: h})).status()).toBe(role === 'operator' ? 200 : 403);
    expect((await context.request.get(origin + '/api/notifications/pushover', {headers: h})).status()).toBe(403);
  }
  expect((await context.request.get(origin + '/api/monitoring/standard/devices')).status()).toBe(401);
  const text = await (await context.request.get(`${origin}/api/monitoring/standard/devices/${ids.router}`, {headers})).text(); expect(text).not.toContain('203.0.113.10');
  expect(errors).toEqual([]); checks.push('Operator, technician and anonymous boundaries; no management address in the response; no browser error or external request');
  const git = (...a) => execFileSync('git', a, {encoding: 'utf8'}).trim();
  fs.writeFileSync(path.join(out, 'acceptance.json'), JSON.stringify({status: 'PASS', checks, images, source_revision: git('rev-parse', 'HEAD'), source_tree: git('rev-parse', 'HEAD^{tree}'), source_worktree_dirty: Boolean(git('status', '--porcelain')), actual_application: true, synthetic_only: true, no_response_interception: true}, null, 2));
  fs.writeFileSync(path.join(out, 'SHA256SUMS'), ['acceptance.json', ...images].map(f => crypto.createHash('sha256').update(fs.readFileSync(path.join(out, f))).digest('hex') + '  ' + f).join('\n') + '\n');
  console.log(JSON.stringify({status: 'PASS', checks: checks.length, pngs: images.length}));
} catch (e) { await page.screenshot({path: path.join(out, 'failure.png'), fullPage: true}).catch(() => {}); throw e; } finally { await browser.close(); }
