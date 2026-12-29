// The three demonstration workflows through normal controls. Same set-up as workflow.e2e.mjs; synthetic data only.
// EVIDENCE=<folder> saves screenshots and the exported files.
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync } from 'node:fs';

const { chromium } = createRequire(import.meta.url)('playwright');
const BASE = process.env.BASE_URL || 'http://localhost:4173';
const OUT = process.env.EVIDENCE;
let failures = 0;
const ok = (pass, label) => { console.log(`${pass ? 'PASS' : 'FAIL'} ${label}`); if (!pass) failures += 1; };
const browser = await chromium.launch();

for (const [width, height] of [[1440, 900], [390, 844]]) {
  const context = await browser.newContext({ viewport: { width, height }, acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  const tab = (name) => page.getByRole('tab', { name, exact: true }).click();
  const button = (name) => page.getByRole('button', { name, exact: true });
  const shot = (name) => OUT && page.screenshot({ path: `${OUT}/${name}-${width}.png`, fullPage: true });
  const download = async (name, file) => {
    const waiting = page.waitForEvent('download');
    await button(name).click();
    const text = readFileSync(await (await waiting).path(), 'utf8');
    if (OUT && width === 1440) writeFileSync(`${OUT}/${file}`, text);
    return text;
  };
  const compare = async (message, expected) => {
    await tab('Changes');
    const before = await page.getByTestId('proposal').count();
    await page.getByLabel('New client message').fill(message);
    await button('Compare with requirements').click();
    await page.getByTestId('proposal').nth(before + expected - 1).waitFor();
    ok(await page.getByTestId('proposal').count() === before + expected, `${width} ${expected} proposal(s) from “${message}”`);
  };
  const card = (text) => page.getByTestId('proposal').filter({ hasText: text });

  // A. Evidence-backed analysis
  await page.goto(`${BASE}/#analyse`);
  await page.locator('textarea').first().fill('We need a website for our dance school with student login, online payment and class booking. It should feel modern. Budget is Rs 80,000. Launch by 15 May 2027. No mobile app is needed.');
  await page.getByRole('button', { name: /Analyse locally/ }).click();
  await page.getByRole('tab', { name: 'Tests' }).waitFor();
  const groups = {};
  for (const name of ['Confirmed', 'Unclear', 'Excluded', 'Missing']) groups[name] = await page.getByRole('region', { name: new RegExp(`^${name} \\(`) }).innerText();
  for (const t of ['student login', 'online payment', 'class booking', 'Budget is Rs 80,000', 'Launch by 15 May 2027']) ok(groups.Confirmed.includes(t), `A ${width} confirmed: ${t}`);
  ok(groups.Unclear.includes('modern'), `A ${width} unclear: modern`);
  ok(groups.Excluded.includes('No mobile app'), `A ${width} excluded: mobile app`);
  ok(!/Budget|Delivery date/.test(groups.Missing), `A ${width} stated budget and deadline are not listed as missing`);
  await page.getByRole('button', { name: 'Show in request: online payment' }).click();
  ok(await page.locator('mark[data-active]').innerText() === 'online payment', `A ${width} evidence points to the exact words`);
  await shot('A-requirements');
  await tab('Questions');
  ok(/visual style|modern/i.test(await page.locator('#view-questions').innerText()), `A ${width} question about the vague wording`);
  await tab('Brief');
  const brief = await page.locator('#view-brief').innerText();
  ok(brief.includes('online payment') && /EXCLUDED BY THE CLIENT/i.test(brief), `A ${width} brief lists scope and exclusion`);
  await shot('A-brief');

  // B. Change management
  await compare('Add a photo gallery. Change the budget to Rs 95,000 and remove online payment.', 3);
  ok(/Tests|Deliverables|flags|review/i.test(await card('remove online payment').innerText()), `B ${width} impact is shown`);
  await shot('B-proposals');
  await card('Change the budget').getByRole('button', { name: 'Approve change' }).click();
  await card('remove online payment').getByRole('button', { name: 'Reject' }).click();
  await tab('Current scope');
  const scopeB = await download('Export scope (CSV)', 'B-current-scope.csv');
  ok(scopeB.includes('Rs 95,000') && !scopeB.includes('"Budget is Rs 80,000","CONFIRMED"'), `B ${width} approved budget is in the export`);
  ok(/"online payment","CONFIRMED"/.test(scopeB), `B ${width} rejected removal changed nothing`);
  ok(!/gallery/i.test(scopeB), `B ${width} undecided addition is not in scope`);
  ok((await download('Download brief', 'B-current-brief.md')).includes('1 proposed change(s) are not decided'), `B ${width} brief names the undecided change`);
  await shot('B-scope');

  // C. Tests and a code-mixed change
  await tab('Tests');
  await button('Generate criteria and tests').click();
  const section = (name) => page.locator('section', { has: page.getByRole('heading', { name }) }).last();
  const login = section(/· student login$/);
  const payment = section(/· online payment/);
  await login.getByRole('button', { name: /^Approve TC-/ }).first().click();
  await payment.getByRole('button', { name: /^Approve TC-/ }).first().click();
  const untouched = await login.innerText();
  await shot('C-tests');
  await compare('Online payment ko optional kar do.', 1);
  ok(await page.getByTestId('proposal').first().getByLabel(/Type of change/).inputValue() === 'modification', `C ${width} code-mixed message is a modification`);
  // The rejected removal is decided, so only this proposal is open for payment.
  await page.getByTestId('proposal').first().getByRole('button', { name: 'Approve change' }).click();
  await tab('Tests');
  ok(await payment.getByText('outdated: requirement changed').count() > 0, `C ${width} payment tests are outdated`);
  ok(await login.innerText() === untouched, `C ${width} login tests are exactly as before`);
  await shot('C-outdated');
  ok(/"yes"/.test(await download('CSV', 'C-tests.csv')), `C ${width} test export marks them outdated`);
  await tab('Current scope');
  const shown = await page.locator('[aria-labelledby="panel-scope-title"]').innerText();
  const scopeC = await download('Export scope (CSV)', 'C-current-scope.csv');
  ok(shown.includes('online payment (optional)') && scopeC.includes('online payment (optional)'), `C ${width} screen and export agree`);
  await tab('Brief');
  ok((await page.locator('#view-brief').innerText()).includes('online payment (optional)'), `C ${width} Brief tab agrees`);
  await tab('Changes');
  await download('Download impact report', 'C-impact-report.html');
  await download('Export project', 'project.json');
  ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${width} no sideways scroll`);
  ok(!errors.length, `${width} no page errors ${errors.join('; ')}`);
  await context.close();
}
await browser.close();
console.log(failures ? `${failures} checks failed` : 'All checks passed');
process.exitCode = failures ? 1 : 0;
