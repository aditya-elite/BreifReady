// End-to-end browser check of the whole workflow, using synthetic data only.
//
// Playwright is not a project dependency. To run it:
//   1. Start the backend on port 8000 with ALLOWED_ORIGINS=http://localhost:4173
//      (raise RATE_LIMIT_PER_MINUTE to 1000 for this run).
//   2. npm run build && npm run preview
//   3. npm install --no-save playwright && npx playwright install chromium
//   4. node e2e/workflow.e2e.mjs
// BASE_URL changes the address; SHOTS=<folder> also saves a screenshot per width.
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';

const { chromium } = createRequire(import.meta.url)('playwright');
const BASE = process.env.BASE_URL || 'http://localhost:4173';
const BRIEF = 'We need an e-commerce website for a bakery. Customer login is required. Admin dashboard is required. Online payment is required. Budget is INR 60,000. Delivery by 25 January 2027.';
const CHANGE = 'Payment integration venda. Cash on delivery mattum podhum. Budget 50,000 ah change pannunga.';

let failures = 0;
const ok = (pass, label) => { console.log(`${pass ? 'PASS' : 'FAIL'} ${label}`); if (!pass) failures += 1; };

// Visible controls with no accessible name, and controls smaller than 24 x 24 px.
const audit = () => {
  const seen = [...document.querySelectorAll('button, a[href], input, select, textarea')].filter((el) => el.offsetParent && el.getClientRects().length);
  const name = (el) => (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.labels?.[0]?.textContent || el.textContent || el.getAttribute('title') || el.getAttribute('placeholder') || '').trim();
  const describe = (el) => `${el.tagName.toLowerCase()} "${name(el).slice(0, 30)}"`;
  const small = seen.filter((el) => {
    const box = (el.type === 'checkbox' || el.type === 'radio') && el.labels?.[0] ? el.labels[0] : el;
    const r = box.getBoundingClientRect();
    // Links inside a sentence are exempt from the minimum target size.
    return !(el.tagName === 'A' && getComputedStyle(el).display === 'inline') && !el.classList.contains('sr-only') && (r.width < 24 || r.height < 24);
  });
  return { unnamed: seen.filter((el) => !name(el)).map(describe), small: small.map(describe) };
};

const browser = await chromium.launch();
for (const width of [1440, 1024, 768, 390, 320]) {
  const page = await browser.newPage({ viewport: { width, height: 900 }, acceptDownloads: true });
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const button = (name) => page.getByRole('button', { name, exact: true });
  const download = async (name) => {
    const waiting = page.waitForEvent('download');
    await button(name).click();
    return readFileSync(await (await waiting).path(), 'utf8');
  };
  const layout = async (label) => {
    ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${width} no sideways scroll: ${label}`);
    const { unnamed, small } = await page.evaluate(audit);
    ok(!unnamed.length, `${width} every control has a name: ${label} ${unnamed.join(', ')}`);
    ok(!small.length, `${width} targets are at least 24px: ${label} ${small.join(', ')}`);
  };

  await page.goto(`${BASE}/#analyse`);
  await page.locator('textarea').first().fill(BRIEF);
  await page.getByRole('button', { name: /Analyse locally/ }).click();
  await page.getByRole('tab', { name: 'Tests' }).waitFor();
  await layout('results');

  await page.getByRole('tab', { name: 'Tests' }).click();
  await button('Generate criteria and tests').click();
  const approve = page.getByRole('button', { name: /^Approve TC-/ }).first();
  await approve.waitFor();
  await approve.focus();
  await page.keyboard.press('Enter');
  ok(await page.evaluate(() => document.activeElement !== null), `${width} approve works from the keyboard`);
  await layout('tests');
  ok((await page.locator('[aria-labelledby="panel-coverage-title"]').textContent()).includes('not code coverage'), `${width} coverage summary`);
  ok((await download('CSV')).includes('Test ID'), `${width} CSV export`);
  ok((await download('Gherkin')).includes('Feature:'), `${width} Gherkin export`);
  ok((await download('Test plan')).includes('# Test plan'), `${width} test plan export`);

  await page.getByRole('tab', { name: 'Changes' }).click();
  await page.getByLabel('New client message').fill(CHANGE);

  // A failed request must leave the workspace as it was.
  await page.route('**/changes/reconcile', (route) => route.fulfill({ status: 500, contentType: 'application/json', body: '{}' }));
  await button('Compare with requirements').click();
  await page.getByRole('alert').first().waitFor();
  ok(await page.getByTestId('proposal').count() === 0, `${width} failed comparison adds no proposals`);
  ok(await page.getByLabel('New client message').inputValue() === CHANGE, `${width} message is kept after a failure`);
  await page.unroute('**/changes/reconcile');

  await button('Compare with requirements').click();
  const cards = page.getByTestId('proposal');
  await cards.first().waitFor();
  const total = await cards.count();
  for (let i = 0; i < total; i += 1) {
    const card = cards.nth(i);
    const box = card.getByRole('checkbox');
    for (let n = await box.count(); n > 0; n -= 1) await box.nth(n - 1).check();
    const accept = card.getByRole('button', { name: 'Approve change' });
    if (await accept.count() && await accept.isEnabled()) await accept.click();
  }
  await layout('changes');
  ok((await download('Download impact report')).includes('History'), `${width} impact report`);
  await page.getByRole('tab', { name: 'Current scope' }).click();
  ok(Number(await page.getByTestId('count-changed').textContent()) >= 1, `${width} current scope updated`);
  await layout('scope');
  const scope = await download('Export scope (CSV)');
  ok(scope.includes('Requirement') && scope.includes('50,000'), `${width} scope export has the new budget`);
  ok((await download('Download brief')).includes('# Current project brief'), `${width} current brief`);
  const search = page.getByLabel('Search current requirements');
  await search.fill('login');
  ok((await page.locator('[aria-labelledby="panel-scope-title"]').textContent()).includes('Customer login'), `${width} search`);
  await search.fill('');

  await button('Save project').click();
  ok(JSON.parse(await download('Export project')).workspace.tests.length > 0, `${width} project export`);
  await page.getByRole('tab', { name: 'Tests' }).click();
  ok((await page.locator('#view-tests').textContent()).includes('outdated'), `${width} outdated tests flagged`);

  await page.reload();
  await button('Open').first().click();
  await page.getByRole('tab', { name: 'Changes' }).click();
  ok(await page.getByTestId('proposal').count() === total, `${width} saved project reopens`);
  await layout('reopened');
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/workflow-${width}.png`, fullPage: true });
  ok(!errors.length, `${width} no page errors ${errors.join('; ')}`);
  await page.close();
}
await browser.close();
console.log(failures ? `${failures} checks failed` : 'All checks passed');
process.exitCode = failures ? 1 : 0;
