import { test, expect } from '@playwright/test';
import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createServer, createConnection } from 'node:net';

let processHandle: ChildProcessWithoutNullStreams;
let dataDir: string;
let base: string;
let port: number;
let accessCode: string;

async function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const probe = createServer();
    probe.once('error', reject);
    probe.listen(0, '127.0.0.1', () => {
      const address = probe.address();
      if (!address || typeof address === 'string') return reject(new Error('No local port'));
      probe.close(() => resolve(address.port));
    });
  });
}

async function startServer(): Promise<void> {
  dataDir = mkdtempSync(join(tmpdir(), 'bme-synthetic-browser-'));
  port = await freePort();
  base = `http://127.0.0.1:${port}`;
  processHandle = spawn('bash', ['./run-dev.sh'], {
    cwd: process.cwd(),
    env: { ...process.env, BME_SYNTHETIC_DIR: dataDir, BME_PORT: String(port), BME_READ_TIMEOUT_SECONDS: '1' },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  await new Promise<void>((resolve, reject) => {
    let output = '';
    let error = '';
    const timer = setTimeout(() => reject(new Error('Synthetic server did not start')), 30_000);
    processHandle.stdout.on('data', chunk => {
      output += String(chunk);
      const match = output.match(/Local access code \(enter in the browser\): ([A-Za-z0-9_-]+)/);
      if (match) { accessCode = match[1]; clearTimeout(timer); resolve(); }
    });
    processHandle.stderr.on('data', chunk => { error += String(chunk); });
    processHandle.once('exit', code => { clearTimeout(timer); reject(new Error(`Synthetic server exited (${code}): ${error.slice(0, 300)}`)); });
  });
}

async function partialUpload(investigation: string, source: string): Promise<void> {
  await new Promise<void>((resolve, reject) => {
    const socket = createConnection(port, '127.0.0.1');
    socket.setTimeout(5_000, () => { socket.destroy(); reject(new Error('Partial upload timed out')); });
    socket.once('error', reject);
    let response = '';
    socket.on('data', chunk => { response += String(chunk); });
    socket.once('close', () => response.includes('408 Request Timeout') ? resolve() : reject(new Error('Expected upload timeout')));
    socket.once('connect', () => socket.write(
      `POST /api/investigations/${investigation}/assets HTTP/1.1\r\n` +
      `Host: 127.0.0.1:${port}\r\nOrigin: ${base}\r\nX-BME-Token: ${accessCode}\r\n` +
      `X-BME-Source: ${source}\r\nX-BME-Filename: partial.txt\r\nContent-Type: text/plain\r\n` +
      `Content-Length: 20\r\nConnection: close\r\n\r\npartial`
    ));
  });
}

test.beforeAll(startServer);
test.afterAll(async () => {
  if (processHandle && processHandle.exitCode === null) {
    processHandle.kill('SIGINT');
    await Promise.race([new Promise(resolve => processHandle.once('exit', resolve)), new Promise(resolve => setTimeout(resolve, 5_000))]);
    if (processHandle.exitCode === null) processHandle.kill('SIGKILL');
  }
  if (dataDir) rmSync(dataDir, { recursive: true, force: true });
});

test('local access, evidence workflow, review history, and reload', async ({ page, request }) => {
  const remoteRequests: string[] = [];
  page.on('request', item => { if (!item.url().startsWith(base)) remoteRequests.push(item.url()); });
  expect((await request.get(`${base}/api/investigations`)).status()).toBe(403);
  await page.goto(base);
  await expect(page.locator('#access-panel')).toBeVisible();
  await expect(page.locator('#application')).toBeHidden();
  await page.locator('#access-code').fill('wrong-code');
  await page.getByRole('button', { name: 'Open workspace' }).click();
  await expect(page.locator('#access-message')).toContainText('Local access code required');
  await page.locator('#access-code').fill(accessCode);
  await page.getByRole('button', { name: 'Open workspace' }).click();
  await expect(page.locator('#application')).toBeVisible();

  await page.locator('#investigation-form input[name="title"]').fill('Synthetic browser case');
  await page.locator('#investigation-form textarea[name="objective"]').fill('Exercise the local workflow');
  await page.locator('#investigation-form button').click();
  await page.locator('#investigation-select').selectOption({ label: 'Synthetic browser case' });
  const investigation = await page.locator('#investigation-select').inputValue();

  await page.locator('#source-form input[name="title"]').fill('Invented source');
  await page.locator('#source-form input[name="acquisition_method"]').fill('Created for browser test');
  await page.locator('#source-form button').click();
  await expect(page.locator('#sources-list')).toContainText('Invented source');
  await page.locator('#asset-source').selectOption({ label: 'Invented source' });
  const source = await page.locator('#asset-source').inputValue();
  await page.locator('#asset-form input[type="file"]').setInputFiles({ name: 'fixture.txt', mimeType: 'text/plain', buffer: Buffer.from('Synthetic browser evidence') });
  await page.locator('#asset-form button').click();
  await expect(page.locator('#assets-list')).toContainText('fixture.txt');

  await page.locator('#evidence-form input[name="title"]').fill('Synthetic observation');
  await page.locator('#evidence-source').selectOption({ label: 'Invented source' });
  await page.locator('#evidence-asset').selectOption({ label: 'fixture.txt' });
  await page.locator('#evidence-form select[name="classification"]').selectOption('synthetic');
  await page.locator('#evidence-form textarea[name="provenance_note"]').fill('From invented source');
  await page.locator('#evidence-form button').click();
  await expect(page.locator('#evidence-list')).toContainText('Synthetic observation');

  await page.locator('#hypothesis-form textarea[name="statement"]').fill('Invented hypothesis');
  await page.locator('#hypothesis-form textarea[name="test_criteria"]').fill('Compare synthetic records');
  await page.locator('#hypothesis-form button').click();
  await page.locator('#link-evidence').selectOption({ label: 'Synthetic observation' });
  await page.locator('#link-hypothesis').selectOption({ label: 'Invented hypothesis' });
  await page.locator('#link-form button').click();
  await expect(page.locator('#links-list')).toContainText('supports');
  await page.locator('#assets-list button').click();
  await expect(page.locator('#message')).toContainText('Original checksum matches');
  await expect(page.locator('#audit-list')).toContainText('asset_imported');

  await partialUpload(investigation, source);
  await page.reload();
  await expect(page.locator('#access-panel')).toBeVisible();
  await page.locator('#access-code').fill(accessCode);
  await page.getByRole('button', { name: 'Open workspace' }).click();
  await page.locator('#investigation-select').selectOption({ label: 'Synthetic browser case' });
  await expect(page.locator('#imports-list')).toContainText('partial.txt');
  await page.locator('#review-import').selectOption({ label: 'partial.txt' });
  await page.locator('#review-form textarea[name="note"]').fill('Synthetic review: re-import later');
  await page.locator('#review-form button').click();
  await expect(page.locator('#imports-list')).toContainText('Synthetic review: re-import later');
  await expect(page.locator('#audit-list')).toContainText('import_reviewed');

  await page.locator('#sources-list .record').getByRole('button', { name: 'Edit' }).click();
  await page.locator('#edit-dialog input[name="title"]').fill('Invented source revised');
  await page.locator('#edit-form').getByRole('button', { name: 'Save changes' }).click();
  await expect(page.locator('#sources-list')).toContainText('Invented source revised');

  await page.locator('#evidence-list .record').getByRole('button', { name: 'Edit' }).click();
  await page.locator('#edit-dialog input[name="title"]').fill('Revised observation');
  await page.locator('#edit-form').getByRole('button', { name: 'Save changes' }).click();
  await expect(page.locator('#evidence-list')).toContainText('Revised observation');

  await page.locator('#hypotheses-list .record').getByRole('button', { name: 'Edit' }).click();
  await page.locator('#edit-dialog textarea[name="statement"]').fill('Revised hypothesis');
  await page.locator('#edit-form').getByRole('button', { name: 'Save changes' }).click();
  await expect(page.locator('#hypotheses-list')).toContainText('Revised hypothesis');

  await page.locator('#links-list .record').getByRole('button', { name: 'Edit' }).click();
  await page.locator('#edit-dialog select[name="relation"]').selectOption('contradicts');
  await page.locator('#edit-form').getByRole('button', { name: 'Save changes' }).click();
  await expect(page.locator('#links-list')).toContainText('contradicts');

  page.once('dialog', dialog => dialog.accept());
  await page.locator('#links-list .record').getByRole('button', { name: 'Remove link' }).click();
  await expect(page.locator('#links-list')).toContainText('None yet.');
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#evidence-list .record').getByRole('button', { name: 'Delete' }).click();
  await expect(page.locator('#evidence-list')).toContainText('None yet.');
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#hypotheses-list .record').getByRole('button', { name: 'Delete' }).click();
  await expect(page.locator('#hypotheses-list')).toContainText('None yet.');
  await expect(page.locator('#sources-list .record').getByRole('button', { name: 'Delete' })).toHaveCount(0);
  await expect(page.locator('#history-list')).toContainText('evidence_deleted');

  await page.getByRole('button', { name: 'Edit details' }).click();
  await page.locator('#edit-dialog input[name="title"]').fill('Synthetic browser case revised');
  await page.locator('#edit-form').getByRole('button', { name: 'Save changes' }).click();
  await expect(page.locator('#investigation-select')).toContainText('Synthetic browser case revised');
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: 'Remove from active list' }).click();
  await expect(page.locator('#workspace')).toBeHidden();
  await expect(page.locator('#archived-list')).toContainText('Synthetic browser case revised');
  await page.locator('#archived-list').getByRole('button', { name: 'Restore' }).click();
  await expect(page.locator('#workspace')).toBeVisible();
  await expect(page.locator('#history-list')).toContainText('investigation_archived');

  const syntheticBoundary = { type: 'Polygon', coordinates: [[
    [-105.05, 39.70], [-105.00, 39.70], [-105.00, 39.74],
    [-105.05, 39.74], [-105.05, 39.70],
  ]] };
  await page.locator('#boundary-form input[name="source_label"]').fill('Invented boundary fixture');
  await page.locator('#boundary-form textarea[name="justification"]').fill('Synthetic map workflow test');
  await page.locator('#boundary-form textarea[name="geojson"]').fill(JSON.stringify(syntheticBoundary));
  await page.locator('#boundary-form button').click();
  await expect(page.locator('#boundary-select')).toContainText('Invented boundary fixture');
  await page.locator('#grid-form button').click();
  await expect(page.locator('#geo-map-note')).toContainText('visible cells');
  await expect(page.locator('#geo-map .geo-cell').first()).toBeVisible();
  await page.locator('#geo-map .geo-cell').first().click();
  await expect(page.locator('#geo-cell-info')).toContainText('Initial prior:');
  await expect(page.locator('#geo-cell-info')).toContainText('Eligible area in boundary:');

  const alaskaBoundary = { type: 'Polygon', coordinates: [[
    [-151.05, 60.00], [-151.00, 60.00], [-151.00, 60.04],
    [-151.05, 60.04], [-151.05, 60.00],
  ]] };
  await page.locator('#boundary-form input[name="source_label"]').fill('Invented Alaska fixture');
  await page.locator('#boundary-form textarea[name="justification"]').fill('Synthetic second region');
  await page.locator('#boundary-form select[name="region"]').selectOption('alaska');
  await page.locator('#boundary-form textarea[name="geojson"]').fill(JSON.stringify(alaskaBoundary));
  await page.locator('#boundary-form button').click();
  await expect(page.locator('#boundary-select')).toContainText('Invented Alaska fixture');
  await page.getByText('Combined regional model', { exact: true }).click();
  await page.locator('#model-form input[name="source_label"]').fill('Invented two-region model');
  await page.locator('#model-form textarea[name="justification"]').fill('Synthetic combined prior');
  await page.locator('#model-conus-boundary').selectOption({ label: 'v1 · Invented boundary fixture' });
  await page.locator('#model-alaska-boundary').selectOption({ label: 'v2 · Invented Alaska fixture' });
  await page.locator('#model-form button').click();
  await expect(page.locator('#model-select')).toContainText('Invented two-region model');
  await expect(page.locator('#geo-model-summary')).toContainText('CONUS:');
  await expect(page.locator('#geo-model-summary')).toContainText('ALASKA:');
  await page.locator('#model-region').selectOption('alaska');
  await expect(page.locator('#geo-map-note')).toContainText('EPSG:3338');
  await page.locator('summary').filter({ hasText: 'Offline reference layer' }).click();
  await page.locator('#reference-form input[name="source_label"]').fill('Invented Alaska line');
  await page.locator('#reference-form select[name="region"]').selectOption('alaska');
  await page.locator('#reference-form textarea[name="geojson"]').fill(JSON.stringify({ type: 'LineString', coordinates: [[-151.04, 60.01], [-151.01, 60.03]] }));
  await page.locator('#reference-form button').click();
  await expect(page.locator('#reference-select')).toContainText('Invented Alaska line');
  await expect(page.locator('#geo-map .geo-reference')).toBeVisible();
  await page.locator('#geo-draw-source').fill('Invented drawn area');
  await page.locator('#geo-draw-justification').fill('Synthetic browser drawing');
  await page.locator('#geo-draw-start').click();
  const box = await page.locator('#geo-map').boundingBox();
  if (!box) throw new Error('Map not visible');
  await page.mouse.click(box.x + box.width / 2 - 18, box.y + box.height / 2 - 18);
  await page.mouse.click(box.x + box.width / 2 + 18, box.y + box.height / 2 - 18);
  await page.mouse.click(box.x + box.width / 2 + 18, box.y + box.height / 2 + 18);
  await page.locator('#geo-draw-finish').click();
  await expect(page.locator('#boundary-select')).toContainText('Invented drawn area');
  expect(remoteRequests).toEqual([]);
});
