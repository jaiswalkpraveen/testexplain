const { test, expect } = require('@playwright/test');
const fs = require('node:fs/promises');
const path = require('node:path');

// Public synthetic input by default. Private real reports stay outside Git.
const reportPath = process.env.TESTEXPLAIN_REPORT ||
  path.resolve(__dirname, '../../src/testexplain/static/samples/checkout-report.json');
const expectedAttempts = Number(process.env.TESTEXPLAIN_EXPECTED_ATTEMPTS || 1);

async function inspect(page) {
  await page.goto('/');
  await page.locator('#fileInput').setInputFiles(reportPath);
  await page.getByRole('button', { name: 'Inspect report (no AI)' }).click();
  await expect(page.locator('#inspection')).toContainText(`${expectedAttempts} failed attempts`);
}

test('human imports a report, runs offline, and downloads explicitly labelled results', async ({ page }) => {
  await inspect(page);
  await expect(page.locator('#inspection')).toContainText('No AI called');
  await page.getByLabel('Provider', { exact: true }).selectOption('fake');
  await page.getByRole('button', { name: 'Analyze', exact: true }).click();
await expect(page.locator('.result-card')).toHaveCount(expectedAttempts);
await expect(page.locator('#results')).toContainText('Dry run — not an AI diagnosis');
await expect(page.locator('#results')).toContainText('Priority 3 / 5');
 await expect(page.locator('.result-card .meta').first()).toContainText('retry 0');
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download results JSON' }).click();
  const download = await downloadPromise;
  const result = JSON.parse(await fs.readFile(await download.path(), 'utf8'));
  expect(result.mode).toBe('dry-run');
  expect(result.results).toHaveLength(expectedAttempts);
});

test('manual analysis requires inspection and AI consent without sending a model request', async ({ page }) => {
  const calls = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname.startsWith('/analyze')) calls.push(request.url());
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Analyze', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Inspect this report');
  await page.locator('#fileInput').setInputFiles(reportPath);
  await page.getByRole('button', { name: 'Inspect report (no AI)' }).click();
  await expect(page.locator('#inspection')).toContainText('No AI called');
  await page.getByRole('button', { name: 'Analyze', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('confirm permission');
  expect(calls).toHaveLength(0);
});

test('editing the report invalidates inspection and consent', async ({ page }) => {
  await inspect(page);
  await page.getByLabel(/I reviewed this input/).check();
  await page.locator('#reportText').fill('{}');
  await expect(page.locator('#inspection')).toBeEmpty();
  await expect(page.getByLabel(/I reviewed this input/)).not.toBeChecked();
  await page.getByRole('button', { name: 'Analyze', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Inspect this report');
});

test('invalid report offers the native JSON recovery command', async ({ page }) => {
  await page.goto('/');
  await page.locator('#reportText').fill('{"rows": []}');
  await page.getByRole('button', { name: 'Inspect report (no AI)' }).click();
  await expect(page.getByRole('alert')).toContainText('--reporter=json');
  await expect(page.locator('#inspection')).toBeEmpty();
});

test('zero failed attempts never claims all tests passed', async ({ page }) => {
  await page.goto('/');
  await page.locator('#reportText').fill(JSON.stringify({
    config: {}, suites: [], stats: {}, errors: [{ message: 'Setup failed' }],
  }));
  await page.getByRole('button', { name: 'Inspect report (no AI)' }).click();
  await expect(page.locator('#inspection')).toContainText('0 failed attempts · 1 run-level errors');
  await page.getByLabel('Provider', { exact: true }).selectOption('fake');
  await page.getByRole('button', { name: 'Analyze', exact: true }).click();
  await expect(page.locator('#results')).toContainText('does not prove all tests passed');
  await expect(page.locator('.result-card')).toHaveCount(0);
});

test('failed new analysis cannot leave a previous result downloadable', async ({ page }) => {
  await inspect(page);
  await page.getByLabel('Provider', { exact: true }).selectOption('fake');
  await page.getByRole('button', { name: 'Analyze', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Download results JSON' })).toBeVisible();
  // Only the external model failure is simulated; the successful run and inspection use the real API.
  await page.route('**/analyze', route => route.fulfill({
    status: 502, contentType: 'application/json', body: '{"detail":"Provider unavailable"}',
  }));
  await page.getByRole('button', { name: 'Analyze', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Provider unavailable');
  await expect(page.getByRole('button', { name: 'Download results JSON' })).toBeHidden();
});
