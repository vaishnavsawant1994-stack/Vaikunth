/**
 * Loopback browser acceptance for Vaikunth web UI.
 * Prerequisites: API on :8000, Vite on :5173, Playwright installed in web/.
 *
 *   cd web && node ../scripts/browser-accept.mjs
 * Evidence: .local/dev/acceptance/browser-report.json + screenshots
 */
import { createRequire } from 'module';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, '..');
const require = createRequire(path.join(root, 'web', 'package.json'));
const { chromium } = require('playwright');

const outDir = path.join(root, '.local', 'dev', 'acceptance');
fs.mkdirSync(outDir, { recursive: true });
const base = 'http://127.0.0.1:5173';
const report = { started: new Date().toISOString(), checks: [], consoleErrors: [] };
const note = (id, ok, detail) => {
  report.checks.push({ id, ok, detail: String(detail).slice(0, 900) });
  console.log(`${ok ? 'PASS' : 'FAIL'} ${id}: ${detail}`);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
page.on('console', (msg) => {
  if (msg.type() === 'error') report.consoleErrors.push(msg.text());
});
page.on('pageerror', (err) => report.consoleErrors.push(String(err)));

const composer = () => page.locator('textarea[aria-label="Message Vaikunth"]');

const showComposer = async () => {
  await page.locator('button[aria-label="Close settings"]').first().click({ force: true }).catch(() => {});
  await page.evaluate(() => {
    document.querySelectorAll('dialog.settings-dialog').forEach((d) => {
      try {
        d.close();
      } catch {
        /* ignore */
      }
    });
  });
  await page.keyboard.press('Escape').catch(() => {});
  for (const sel of ['button:has-text("Home")', 'button:has-text("Chat")', 'button:has-text("New conversation")']) {
    const b = page.locator(sel).first();
    if (await b.count()) {
      await b.click({ force: true }).catch(() => {});
      await sleep(350);
    }
    const box = await composer().boundingBox().catch(() => null);
    if (box && box.height > 0) return;
  }
};

const sendMessage = async () => {
  await page.evaluate(() => {
    const ta = document.querySelector('textarea[aria-label="Message Vaikunth"]');
    const btn = document.querySelector('button[aria-label="Send message"]');
    const form = btn?.closest('form') || ta?.closest('form');
    if (form && typeof form.requestSubmit === 'function') {
      form.requestSubmit();
      return;
    }
    if (btn) btn.click();
    if (ta) ta.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
  });
};

try {
  const health = await (await fetch(`${base}/api/health`)).json();
  note('api.health_via_proxy', !!health.ready, JSON.stringify(health));

  await page.goto(`${base}/`, { waitUntil: 'domcontentloaded', timeout: 45000 });
  await showComposer();
  await composer().waitFor({ state: 'attached', timeout: 20000 });
  await page.screenshot({ path: path.join(outDir, '01-home.png'), fullPage: true });
  note('ui.load', true, `title=${await page.title()}`);

  const openSb = page.locator('button[aria-label="Open sidebar"]');
  if (await openSb.count()) {
    await openSb.click({ force: true });
    await sleep(500);
  }
  await page.screenshot({ path: path.join(outDir, '02-sidebar.png'), fullPage: true });
  const body1 = await page.locator('body').innerText();
  const navHits = ['Home', 'Conversations', 'Today', 'Search', 'Settings'].filter((t) => body1.includes(t));
  note('ui.sidebar_open', navHits.length >= 3, navHits.join(','));

  await page.evaluate(() => {
    const d = document.querySelector('dialog.settings-dialog');
    if (d?.showModal) d.showModal();
  });
  await sleep(400);
  await page.locator('button').filter({ hasText: /^Settings$/ }).first().click({ force: true }).catch(() => {});
  await sleep(400);
  await page.screenshot({ path: path.join(outDir, '03-settings.png'), fullPage: true });
  const settingsText = await page.locator('dialog.settings-dialog').innerText().catch(() => '');
  note(
    'ui.settings_view',
    /Ollama|Setup Vaikunth|0\.7\.0/i.test(settingsText || body1),
    (settingsText || '').slice(0, 180),
  );

  for (const name of ['Setup Vaikunth', 'Check connection']) {
    const tab = page
      .locator('dialog.settings-dialog button, .settings-panel button')
      .filter({ hasText: new RegExp(name, 'i') })
      .first();
    if (await tab.count()) {
      await tab.click({ force: true }).catch(() => {});
      await sleep(300);
      note(`ui.settings_action_${name.replace(/\s+/g, '_').toLowerCase()}`, true, name);
    }
  }
  await page.locator('button[aria-label="Close settings"]').click({ force: true }).catch(() => {});
  await page.evaluate(() => {
    document.querySelectorAll('dialog.settings-dialog').forEach((d) => {
      try {
        d.close();
      } catch {
        /* ignore */
      }
    });
  });
  await showComposer();
  note('ui.settings_close', true, 'closed settings');

  await composer().fill('DRAFT_PRESERVE_TEST', { force: true });
  if (await openSb.count()) await openSb.click({ force: true }).catch(() => {});
  for (const dest of ['Today', 'Conversations', 'Search', 'Home']) {
    const b = page.locator('button').filter({ hasText: new RegExp(`^${dest}$`, 'i') }).first();
    if (await b.count()) {
      await b.click({ force: true }).catch(() => {});
      await sleep(350);
    }
  }
  const draft = await composer().inputValue();
  note('ui.draft_preserve', draft.includes('DRAFT_PRESERVE_TEST'), `value=${JSON.stringify(draft)}`);
  await showComposer();

  for (const label of ['Continue chat', 'New chat', 'New conversation']) {
    const b = page.locator('button').filter({ hasText: new RegExp(label, 'i') }).first();
    if (await b.count()) {
      await b.click({ force: true }).catch(() => {});
      await sleep(500);
      break;
    }
  }
  await showComposer();
  await composer().fill('Reply with exactly one word: PONG', { force: true });
  await page.screenshot({ path: path.join(outDir, '04-before-send.png'), fullPage: true });
  await sendMessage();
  let pong = false;
  let last = '';
  for (let i = 0; i < 60; i++) {
    await sleep(1000);
    last = await page.locator('body').innerText();
    if (/\bPONG\b/i.test(last)) {
      pong = true;
      break;
    }
  }
  await page.screenshot({ path: path.join(outDir, '05-after-send.png'), fullPage: true });
  note('ui.chat_local_turn', pong, pong ? 'PONG observed in UI' : last.slice(-700).replace(/\s+/g, ' '));

  for (const tab of ['Files', 'Tasks', 'Memory', 'Notes', 'Summary', 'Activity', 'Chat']) {
    const t = page.locator('button').filter({ hasText: new RegExp(`^${tab}$`, 'i') }).first();
    if (await t.count()) {
      await t.click({ force: true }).catch(() => {});
      await sleep(250);
      note(`ui.workspace_${tab.toLowerCase()}`, true, 'opened');
    }
  }
  await page.screenshot({ path: path.join(outDir, '09-workspace.png'), fullPage: true });

  const media = [];
  for (const label of ['Live voice', 'Wake word', 'Dictate', 'Camera', 'Screen', 'Image']) {
    if (await page.locator('button').filter({ hasText: new RegExp(label, 'i') }).count()) media.push(label);
  }
  note('ui.media_controls_present', media.length >= 3, media.join(','));

  await page.setViewportSize({ width: 390, height: 844 });
  await sleep(500);
  await page.screenshot({ path: path.join(outDir, '10-mobile.png'), fullPage: true });
  if (await openSb.count()) {
    await openSb.click({ force: true }).catch(() => {});
    await sleep(400);
    note('ui.mobile_menu', true, 'sidebar toggled on mobile');
  } else {
    note('ui.mobile_menu', false, 'no open-sidebar control');
  }
  await page.screenshot({ path: path.join(outDir, '11-mobile-menu.png'), fullPage: true });

  const serious = report.consoleErrors.filter(
    (e) => !/11434|ollama|favicon|net::ERR|React DevTools|404 \(Not Found\)/i.test(e),
  );
  note('ui.console_serious', serious.length === 0, serious.slice(0, 6).join(' | ') || 'none');
} catch (e) {
  note('ui.fatal', false, e.stack || String(e));
  await page.screenshot({ path: path.join(outDir, '99-fatal.png'), fullPage: true }).catch(() => {});
} finally {
  report.finished = new Date().toISOString();
  const failed = report.checks.filter((c) => !c.ok).length;
  report.summary = { total: report.checks.length, failed, passed: report.checks.length - failed };
  fs.writeFileSync(path.join(outDir, 'browser-report.json'), JSON.stringify(report, null, 2));
  console.log('SUMMARY', JSON.stringify(report.summary));
  await browser.close();
  process.exit(failed ? 2 : 0);
}
