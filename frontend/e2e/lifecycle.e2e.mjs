// Browser check of one requirement's whole life: analyse, write tests, remove, undo, reopen; plus failures and accessibility.
// Same set-up as workflow.e2e.mjs. Synthetic data only. SHOTS=<folder> saves screenshots.
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';

const { chromium } = createRequire(import.meta.url)('playwright');
const BASE = process.env.BASE_URL || 'http://localhost:4173';
const REQUEST = 'Build a pet clinic website with login, payment and appointment booking. It should look modern. Budget ₹50,000. Deliver by 25 January 2027. No mobile app is needed. ब्लॉग भी चाहिए।';
const SIZES = [[390, 844], [768, 1024], [1280, 800], [1440, 900]];

let failures = 0;
const ok = (pass, label) => { console.log(`${pass ? 'PASS' : 'FAIL'} ${label}`); if (!pass) failures += 1; };
const browser = await chromium.launch();

for (const [width, height] of SIZES) {
  const at = `${width}x${height}`;
  const context = await browser.newContext({ viewport: { width, height }, acceptDownloads: true, permissions: ['clipboard-read', 'clipboard-write'] });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const button = (name) => page.getByRole('button', { name, exact: true });
  const tab = (name) => page.getByRole('tab', { name, exact: true }).click();
  const shot = async (name) => process.env.SHOTS && page.screenshot({ path: `${process.env.SHOTS}/${name}-${width}.png` });
  const fits = async (label) => {
    ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${at} no sideways scroll: ${label}`);
    const cut = await page.evaluate(() => [...document.querySelectorAll('main button, main input, main select, main textarea')]
      .filter((el) => el.offsetParent && !el.closest('[role=tablist]') && !el.closest('.overflow-x-auto'))
      .filter((el) => { const r = el.getBoundingClientRect(); return r.width && (r.left < -1 || r.right > innerWidth + 1); }).map((el) => (el.textContent || el.ariaLabel || el.tagName).slice(0, 40)));
    ok(!cut.length, `${at} no clipped controls: ${label} ${cut.join(', ')}`);
  };
  const download = async (name) => {
    const waiting = page.waitForEvent('download');
    await button(name).click();
    return readFileSync(await (await waiting).path(), 'utf8');
  };
  const count = async (key) => Number(await page.getByTestId(`count-${key}`).textContent());

  await page.goto(BASE);
  await fits('home');
  await button('Start analysing').first().click();
  await page.locator('textarea').first().fill(REQUEST);

  // The first call fails twice, so the reader sees the error, keeps the text and retries.
  await page.route('**/analyze/local', (route) => route.abort());
  await page.getByRole('button', { name: /Analyse locally/ }).click();
  await page.getByRole('alert').waitFor();
  ok(await page.locator('textarea').first().inputValue() === REQUEST, `${at} text kept after a network failure`);
  await page.unroute('**/analyze/local');
  await button('Retry').click();
  await page.getByRole('tab', { name: 'Tests' }).waitFor();
  const requirements = await page.locator('#panel-requirements-title').evaluate((el) => el.closest('section').innerText);
  for (const title of ['login', 'payment', 'appointment booking', 'Budget ₹50,000', 'Deliver by 25 January 2027', 'No mobile app is needed', 'ब्लॉग भी चाहिए']) ok(requirements.includes(title), `${at} requirement found: ${title}`);
  ok(/EXCLUDED \(1\)/i.test(requirements), `${at} exclusion has its own group`);
  ok(await page.locator('mark').count() > 5, `${at} evidence is highlighted`);
  await fits('requirements');
  await shot('requirements');

  await tab('Tests');
  await button('Generate criteria and tests').click();
  const section = (name) => page.locator('section', { has: page.getByRole('heading', { name }) }).last();
  const login = section(/· login$/);
  const payment = section(/· payment$/);
  await login.getByRole('button', { name: /^Approve TC-/ }).first().click();
  await payment.getByRole('button', { name: /^Approve TC-/ }).first().click();
  await payment.getByRole('combobox').first().selectOption('passed');
  await fits('tests');
  await shot('tests');

  await tab('Changes');
  await page.getByLabel('New client message').fill('Payment nahi chahiye. Budget 60,000 kar do.');
  await button('Compare with requirements').dblclick();
  const cards = page.getByTestId('proposal');
  await cards.nth(1).waitFor();
  ok(await cards.count() === 2, `${at} a double click compares the message once`);
  const removal = cards.filter({ hasText: 'Payment nahi chahiye' });
  const budget = cards.filter({ hasText: 'Budget 60,000 kar do' });
  ok((await budget.getByLabel(/Requirement wording/).inputValue()).includes('₹60,000'), `${at} new budget wording is suggested`);
  ok((await budget.getByLabel(/Type of change/).inputValue()) === 'modification', `${at} budget is read as a modification`);
  await fits('changes');
  await shot('changes');
  await removal.getByRole('button', { name: 'Approve change' }).click();
  await budget.getByRole('button', { name: 'Approve change' }).click();

  await tab('Current scope');
  const scopeText = await page.locator('[aria-labelledby="panel-scope-title"] > ul').last().innerText();
  ok(!/\bpayment confirmed/i.test(scopeText) && scopeText.includes('Budget ₹60,000') && !scopeText.includes('Budget ₹50,000'), `${at} current scope: payment gone, budget updated`);
  ok(await count('removed') === 1, `${at} one removed`);
  const brief = await download('Download brief');
  ok(brief.includes('Budget ₹60,000') && /## Removed from scope[\s\S]*payment/.test(brief) && !/## Confirmed[\s\S]*?- R\d+ payment[\s\S]*?##/.test(brief), `${at} brief shows the approved state`);
  ok(!/"payment","CONFIRMED"/.test(await download('Export scope (CSV)')), `${at} CSV has no removed requirement`);
  await fits('scope');
  await shot('scope');

  await tab('Brief');
  const briefTab = await page.locator('#view-brief').innerText();
  ok(briefTab.includes('Budget ₹60,000') && !/^payment$/m.test(briefTab), `${at} Brief tab agrees`);
  await tab('Tests');
  ok(await page.locator('[aria-labelledby="panel-archive-title"]').innerText().then((t) => t.includes('was removed') && t.includes('passed')), `${at} payment tests archived with their result`);
  ok(await login.getByText('approved').count() > 0 && await login.getByText('outdated').count() === 0, `${at} login tests still approved`);
  ok(!(await download('CSV')).includes('payment'), `${at} test export leaves payment out`);

  await tab('Changes');
  await removal.getByRole('button', { name: 'Undo decision' }).click();
  await tab('Current scope');
  ok(await count('removed') === 0 && (await page.locator('[aria-labelledby="panel-scope-title"] > ul').last().innerText()).includes('payment'), `${at} undo restores payment`);
  await tab('Tests');
  ok(await payment.getByText('approved').count() > 0 && await page.locator('[aria-labelledby="panel-archive-title"]').count() === 0, `${at} undo restores its approved tests`);

  // Markup in a client message is shown as text.
  await tab('Changes');
  await page.getByLabel('New client message').fill('Add a <img src=x onerror="window.hacked=1"> gallery');
  await button('Compare with requirements').click();
  await cards.nth(2).waitFor();
  ok(await page.evaluate(() => window.hacked === undefined && !document.querySelector('main img')), `${at} markup is not run`);
  const report = await download('Download impact report');
  ok(!report.includes('<img src=x'), `${at} markup is escaped in the report`);

  // Keyboard only: the tab list and a visible focus ring.
  await page.getByRole('tab', { name: 'Changes', exact: true }).focus();
  await page.keyboard.press('ArrowRight');
  ok(await page.getByRole('tab', { name: 'Current scope' }).getAttribute('aria-selected') === 'true', `${at} arrow keys move between tabs`);
  ok(await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle !== 'none'), `${at} focus is visible`);

  await button('Save project').click();
  await page.reload();
  await button('Open').first().click();
  await tab('Changes');
  ok(await cards.count() === 3, `${at} project reopens with its history`);
  ok(!errors.length, `${at} no page errors ${errors.join('; ')}`);

  // Cancelling keeps the text, and a slow answer to a cancelled request is ignored.
  await page.goto('about:blank');
  await page.goto(`${BASE}/#analyse`);
  await page.locator('textarea').first().fill(REQUEST);
  await page.route('**/analyze', async (route) => { await new Promise((r) => setTimeout(r, 1500)); await route.fulfill({ status: 503, contentType: 'application/json', body: '{"error":{"code":"PROVIDER_UNAVAILABLE","message":"The analysis service is temporarily unavailable."}}' }).catch(() => {}); });
  await button('Analyse Request').click();
  await button('Cancel').click();
  await page.waitForTimeout(1800);
  ok(await page.getByRole('alert').count() === 0 && await page.locator('textarea').first().inputValue() === REQUEST, `${at} cancel keeps the text and ignores the late answer`);
  await button('Analyse Request').click();
  await button('Use rule-based analysis instead').click();
  await page.getByTestId('local-rules-banner').waitFor();
  ok(true, `${at} rule-based analysis can be chosen after a provider failure`);
  await context.close();
}
await browser.close();
console.log(failures ? `${failures} checks failed` : 'All checks passed');
process.exitCode = failures ? 1 : 0;
