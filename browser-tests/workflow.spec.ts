import { test, expect, type Page } from '@playwright/test';
import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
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

async function openAdvanced(page: Page, name: string) {
  await page.locator('#advanced-menu > summary').click();
  await page.getByRole('button', { name, exact: true }).click();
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

test('draw the first area, undo a corner, and cancel with Escape', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto(base);
  await page.locator('#access-code').fill(accessCode);
  await page.getByRole('button', { name: 'Open workspace' }).click();
  await page.locator('#investigation-form input[name="title"]').fill('Invented first drawing');
  await page.locator('#investigation-form button').click();
  await page.locator('#investigation-select').selectOption({ label: 'Invented first drawing' });
  await openAdvanced(page, 'Map & areas');
  await page.locator('#geo-draw-region').selectOption('alaska');
  await page.locator('#geo-draw-start').click();
  await expect(page.locator('#geo-map')).toHaveClass(/drawing/);
  await page.keyboard.press('Escape');
  await expect(page.locator('#geo-map')).not.toHaveClass(/drawing/);
  await page.locator('#geo-draw-start').click();
  const map = page.locator('#geo-map');
  await expect(map).toHaveClass(/drawing/);
  for (const [x, y] of [[0.47, 0.46], [0.53, 0.46], [0.53, 0.54], [0.47, 0.54]]) {
    const box = (await map.boundingBox())!;
    await map.click({ position: { x: box.width * x, y: box.height * y } });
  }
  await expect(page.locator('#geo-map-note')).toContainText('4 corners');
  const drawingPanel = (await page.locator('.geo-map-panel').boundingBox())!;
  const cancel = (await page.locator('#geo-draw-cancel').boundingBox())!;
  expect(cancel.x + cancel.width).toBeLessThanOrEqual(drawingPanel.x + drawingPanel.width + 1);
  await page.locator('#geo-draw-undo').click();
  await expect(page.locator('#geo-map-note')).toContainText('3 corners');
  await page.locator('#geo-draw-source').fill('Invented drawn area');
  await page.locator('#geo-draw-justification').fill('Synthetic drawing test');
  await page.locator('#geo-draw-finish').click();
  await expect(page.locator('#boundary-select')).toContainText('Invented drawn area');
});

test('local access, evidence workflow, review history, and reload', async ({ page, request }) => {
  const remoteRequests: string[] = [];
  page.on('request', item => { if (!item.url().startsWith(base) && !item.url().startsWith('blob:')) remoteRequests.push(item.url()); });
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
  await expect(page.locator('#investigation-select option:checked')).toHaveText('Synthetic browser case');
  await expect(page.locator('#view-overview')).toBeVisible();
  const investigation = await page.locator('#investigation-select').inputValue();
  await openAdvanced(page, 'Sources & files');

  await page.locator('#source-form input[name="title"]').fill('Invented source');
  await page.locator('#source-form input[name="acquisition_method"]').fill('Created for browser test');
  await page.locator('#source-form button').click();
  await expect(page.locator('#sources-list')).toContainText('Invented source');
  await page.locator('#asset-source').selectOption({ label: 'Invented source' });
  const source = await page.locator('#asset-source').inputValue();
  await page.locator('#asset-form input[type="file"]').setInputFiles({ name: 'café’s 試験.txt', mimeType: 'text/plain', buffer: Buffer.from('Synthetic browser evidence <b>literal text</b>') });
  await page.locator('#asset-form button').click();
  await expect(page.locator('#assets-list')).toContainText('café’s 試験.txt');
  const original = page.locator('#assets-list p').filter({ hasText: 'café’s 試験.txt' });
  await original.getByRole('button', { name: 'Open saved file' }).click();
  await expect(page.locator('#asset-preview pre')).toHaveText('Synthetic browser evidence <b>literal text</b>');
  await expect(page.locator('#asset-preview b')).toHaveCount(0);
  const [download] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('link', { name: 'Download original' }).click(),
  ]);
  expect(download.suggestedFilename()).toBe('café’s 試験.txt');
  expect(readFileSync((await download.path())!, 'utf8')).toBe('Synthetic browser evidence <b>literal text</b>');
  await page.getByRole('button', { name: 'Close', exact: true }).click();
  await page.locator('#asset-source').selectOption(source);
  await page.locator('#asset-form input[type="file"]').setInputFiles({
    name: 'Invented same bytes.txt', mimeType: 'text/plain',
    buffer: Buffer.from('Synthetic browser evidence <b>literal text</b>'),
  });
  page.once('dialog', dialog => { expect(dialog.message()).toContain('same SHA-256'); return dialog.dismiss(); });
  await page.locator('#asset-form button').click();
  await expect(page.locator('#message')).toContainText('Duplicate upload canceled');
  await expect(page.locator('#assets-list')).not.toContainText('Invented same bytes.txt');
  page.once('dialog', dialog => dialog.accept());
  await page.locator('#asset-form button').click();
  await expect(page.locator('#assets-list')).toContainText('Invented same bytes.txt');
  await page.locator('#asset-source').selectOption(source);
  await page.locator('#asset-form input[type="file"]').setInputFiles({
    name: 'Invented pixel.png', mimeType: 'image/png',
    buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aSioAAAAASUVORK5CYII=', 'base64'),
  });
  await page.locator('#asset-form button').click();
  const image = page.locator('#assets-list p').filter({ hasText: 'Invented pixel.png' });
  await image.getByRole('button', { name: 'Open saved file' }).click();
  await expect.poll(() => page.locator('#asset-preview img').evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(1);
  await page.getByRole('button', { name: 'Close', exact: true }).click();
  await openAdvanced(page, 'Evidence & ideas');

  await page.locator('#evidence-form input[name="title"]').fill('Synthetic observation');
  await page.locator('#evidence-source').selectOption({ label: 'Invented source' });
  await page.locator('#evidence-asset').selectOption({ label: 'café’s 試験.txt' });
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
  await openAdvanced(page, 'Sources & files');
  await original.getByRole('button', { name: 'Check saved file' }).click();
  await openAdvanced(page, 'Review & history');
  await expect(page.locator('#message')).toContainText('Saved file matches');
  await expect(page.locator('#audit-list')).toContainText('asset_imported');

  await partialUpload(investigation, source);
  await page.reload();
  await expect(page.locator('#access-panel')).toBeVisible();
  await page.locator('#access-code').fill(accessCode);
  await page.getByRole('button', { name: 'Open workspace' }).click();
  await page.locator('#investigation-select').selectOption({ label: 'Synthetic browser case' });
  await openAdvanced(page, 'Review & history');
  await expect(page.locator('#imports-list')).toContainText('partial.txt');
  await page.locator('#review-import').selectOption({ label: 'partial.txt' });
  await page.locator('#review-form textarea[name="note"]').fill('Synthetic review: re-import later');
  await page.locator('#review-form button').click();
  await expect(page.locator('#imports-list')).toContainText('Synthetic review: re-import later');
  await expect(page.locator('#audit-list')).toContainText('import_reviewed');

  await openAdvanced(page, 'Sources & files');
  await page.locator('#sources-list .record').getByRole('button', { name: 'Edit' }).click();
  await page.locator('#edit-dialog input[name="title"]').fill('Invented source revised');
  await page.locator('#edit-form').getByRole('button', { name: 'Save changes' }).click();
  await expect(page.locator('#sources-list')).toContainText('Invented source revised');

  await openAdvanced(page, 'Evidence & ideas');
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
  await expect(page.locator('#links-list')).toContainText('challenges');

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
  await openAdvanced(page, 'Review & history');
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

  await openAdvanced(page, 'Map & areas');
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
  await expect(page.locator('#geo-map-note')).toContainText('visible squares');
  await expect(page.locator('#geo-map .geo-cell').first()).toBeVisible();
  await page.locator('#geo-map .geo-cell').first().click();
  await expect(page.locator('#geo-cell-info')).toContainText('Initial area share:');
  await expect(page.locator('#geo-cell-info')).toContainText('Part inside the area:');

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
  await page.getByText('Combine areas into a new map model', { exact: true }).click();
  await page.locator('#model-form input[name="source_label"]').fill('Invented two-region model');
  await page.locator('#model-form textarea[name="justification"]').fill('Synthetic combined prior');
  await page.locator('#model-conus-boundary').selectOption({ label: 'Version 1 · Invented boundary fixture' });
  await page.locator('#model-alaska-boundary').selectOption({ label: 'Version 2 · Invented Alaska fixture' });
  await page.locator('#model-form button').click();
  await expect(page.locator('#model-select')).toContainText('Invented two-region model');
  await expect(page.locator('#geo-model-summary')).toContainText('Lower 48 states:');
  await expect(page.locator('#geo-model-summary')).toContainText('Alaska:');
  await page.locator('#model-region').selectOption('alaska');
  await expect(page.locator('#geo-map-note')).toContainText('Alaska');
  await page.locator('summary').filter({ hasText: 'Add a background line or area' }).click();
  await page.locator('#reference-form input[name="source_label"]').fill('Invented Alaska line');
  await page.locator('#reference-form select[name="region"]').selectOption('alaska');
  await page.locator('#reference-form textarea[name="geojson"]').fill(JSON.stringify({ type: 'LineString', coordinates: [[-151.04, 60.01], [-151.01, 60.03]] }));
  await page.locator('#reference-form button').click();
  await expect(page.locator('#reference-select')).toContainText('Invented Alaska line');
  await expect(page.locator('#geo-map .geo-reference')).toBeVisible();
  await page.locator('#geo-draw-source').fill('Invented drawn area');
  await page.locator('#geo-draw-justification').fill('Synthetic browser drawing');
  await page.locator('#geo-draw-start').click();
  await expect(page.locator('#geo-map')).toHaveClass(/drawing/);
  const box = await page.locator('#geo-map').boundingBox();
  if (!box) throw new Error('Map not visible');
  await page.mouse.click(box.x + box.width / 2 - 18, box.y + box.height / 2 - 18);
  await page.mouse.click(box.x + box.width / 2 + 18, box.y + box.height / 2 - 18);
  await page.mouse.click(box.x + box.width / 2 + 18, box.y + box.height / 2 + 18);
  await page.locator('#geo-draw-finish').click();
  await expect(page.locator('#boundary-select')).toContainText('Invented drawn area');
  await page.locator('#annotation-form input[name="title"]').fill('Invented mapped claim');
  await page.locator('#annotation-form textarea[name="note"]').fill('A synthetic area to review');
  await page.locator('#annotation-form select[name="proposed_effect"]').selectOption('exclude');
  await page.locator('#annotation-source').selectOption({ label: 'Invented source revised' });
  await page.locator('#annotation-form textarea[name="geojson"]').fill(JSON.stringify({ type: 'Polygon', coordinates: [[
    [-105.04, 39.71], [-105.03, 39.71], [-105.03, 39.72], [-105.04, 39.72], [-105.04, 39.71],
  ]] }));
  await page.locator('#annotation-form button#save-annotation').click();
  await expect(page.locator('#annotations-list')).toContainText('Waiting for review');
  await page.locator('#annotation-form input[name="title"]').fill('Invented draft note');
  await page.locator('#annotation-form textarea[name="note"]').fill('Synthetic draft target');
  await page.locator('#annotation-source').selectOption({ label: 'Invented source revised' });
  await page.locator('#annotation-form textarea[name="geojson"]').fill(JSON.stringify({ type: 'Point', coordinates: [-105.03, 39.72] }));
  await page.locator('#save-annotation').click();
  const draftNote = page.locator('.annotation-record').filter({ hasText: 'Invented draft note' });
  const claim = page.locator('.annotation-record').filter({ hasText: 'Invented mapped claim' });
  await draftNote.locator('textarea').fill('Unsaved synthetic review');
  await claim.locator('textarea').fill('Accepted synthetic example');
  await claim.getByRole('button', { name: 'Record decision' }).click();
  await expect(draftNote.locator('textarea')).toHaveValue('Unsaved synthetic review');
  await expect(page.locator('#annotations-list')).toContainText('Accepted');
  await page.locator('#annotations-list').getByRole('button', { name: 'Offer as model exclusion' }).click();
  await expect(page.locator('#model-conus-exclusion')).toContainText('Invented mapped claim');
  await expect(page.getByRole('button', { name: 'Offer as model exclusion' })).toHaveCount(0);
  await claim.getByRole('button', { name: 'Show on map' }).click();
  await expect(page.locator('#geo-map .geo-annotation')).toBeVisible();
  expect(remoteRequests).toEqual([]);
});

test('probability comparison creates a reversible version and shows conditional map shares', async ({ page }) => {
  const remoteRequests: string[] = [];
  page.on('request', item => { if (!item.url().startsWith(base)) remoteRequests.push(item.url()); });
  await page.goto(base);
  await page.locator('#access-code').fill(accessCode);
  await page.getByRole('button', { name: 'Open workspace' }).click();
  await page.locator('#investigation-form input[name="title"]').fill('Invented probability browser case');
  await page.locator('#investigation-form button').click();
  await page.locator('#investigation-select').selectOption({ label: 'Invented probability browser case' });
  await openAdvanced(page, 'Sources & files');
  await page.locator('#source-form input[name="title"]').fill('Invented probability source');
  await page.locator('#source-form input[name="acquisition_method"]').fill('Created for browser test');
  await page.locator('#source-form button').click();
  await page.locator('#asset-source').selectOption({ label: 'Invented probability source' });
  await page.locator('#asset-form input[type="file"]').setInputFiles({ name: 'probability.txt', mimeType: 'text/plain', buffer: Buffer.from('Invented observation') });
  await page.locator('#asset-form button').click();
  await openAdvanced(page, 'Evidence & ideas');
  await page.locator('#evidence-form input[name="title"]').fill('Invented probability evidence');
  await page.locator('#evidence-source').selectOption({ label: 'Invented probability source' });
  await page.locator('#evidence-asset').selectOption({ label: 'probability.txt' });
  await page.locator('#evidence-form select[name="kind"]').selectOption('observation');
  await page.locator('#evidence-form textarea[name="provenance_note"]').fill('Invented file for calculation test');
  await page.locator('#evidence-form button').click();
  for (const idea of ['Invented idea A', 'Invented idea B']) {
    await page.locator('#hypothesis-form textarea[name="statement"]').fill(idea);
    await page.locator('#hypothesis-form textarea[name="test_criteria"]').fill('Compare invented outcomes');
    await page.locator('#hypothesis-form button').click();
  }
  await openAdvanced(page, 'Map & areas');
  await page.locator('#boundary-form input[name="source_label"]').fill('Invented probability area');
  await page.locator('#boundary-form textarea[name="justification"]').fill('Synthetic browser calculation');
  await page.locator('#boundary-form textarea[name="geojson"]').fill(JSON.stringify({ type: 'Polygon', coordinates: [[
    [-105.05, 39.70], [-105.01, 39.70], [-105.01, 39.74], [-105.05, 39.74], [-105.05, 39.70],
  ]] }));
  await page.locator('#boundary-form button').click();
  await page.getByText('Combine areas into a new map model', { exact: true }).click();
  await page.locator('#model-form input[name="source_label"]').fill('Invented probability base map');
  await page.locator('#model-form textarea[name="justification"]').fill('Starting map for browser test');
  await page.locator('#model-conus-boundary').selectOption({ label: 'Version 1 · Invented probability area' });
  await page.locator('#model-form button').click();
  await page.locator('#probability-base-map').selectOption({ label: 'Version 1 · Invented probability base map' });
  await expect(page.locator('#probability-scenarios .probability-scenario')).toHaveCount(2);
  await page.locator('#probability-scenarios input[type="checkbox"]').first().check();
  await page.locator('#probability-scenarios input[type="checkbox"]').last().check();
  await page.locator('#probability-base-form input[name="title"]').fill('Invented comparison');
  await page.locator('#probability-base-form textarea[name="reason"]').fill('Equal starting shares for synthetic ideas');
  await page.locator('#probability-base-form button[type=submit]').click();
  await expect(page.locator('#message')).toContainText('Comparison version saved');
  await expect(page.locator('#probability-select')).toContainText('Invented comparison');
  await expect(page.locator('#probability-summary')).toContainText('Start 50.00% → Result 50.00%');
  await page.locator('#probability-evidence').selectOption({ label: 'Invented probability evidence' });
  await page.locator('#probability-update-form select[name="target"]').selectOption('outside');
  await page.locator('#probability-update-form input[name="dependency_group"]').fill('Invented report A');
  await page.locator('#probability-update-form textarea[name="independence_note"]').fill('One invented report with explicit synthetic likelihoods');
  const likelihoods = page.locator('#probability-likelihoods input');
  await likelihoods.first().fill('2');
  await likelihoods.last().fill('1');
  await page.locator('#probability-update-form input[name="title"]').fill('After invented observation');
  await page.locator('#probability-update-form textarea[name="reason"]').fill('Exercise one reversible update');
  await page.locator('#probability-update-form button').click();
  await expect(page.locator('#probability-updates')).toContainText('Evidence updates in this version: 1');
  await expect(page.locator('#probability-summary')).toContainText('52.38%');
  await page.getByRole('button', { name: 'Show result on map' }).click();
  await expect(page.locator('#map-result-legend')).toBeVisible();
  await expect(page.locator('#geo-map .geo-cell').first()).toBeVisible();
  await page.locator('#geo-map .geo-cell').first().click();
  await expect(page.locator('#geo-cell-info')).toContainText('Comparison starting share');
  await expect(page.locator('#geo-cell-info')).toContainText('Result share under entered assumptions');
  await expect(page.locator('#geo-cell-info')).not.toContainText('Map notes have not changed');
  page.once('dialog', dialog => dialog.accept('Compare without the invented observation'));
  await page.getByRole('button', { name: 'Leave out in a new version' }).click();
  await expect(page.locator('#probability-updates')).toContainText('Evidence updates in this version: 0');
  await expect(page.locator('#probability-summary')).toContainText('Result 50.00%');
  const revise = page.getByRole('button', { name: 'Change starting shares in a new version' });
  const comparisonForm = page.locator('#probability-base-form');
  await revise.click();
  await expect(comparisonForm).toHaveAttribute('data-parent-id', /[a-f0-9]{32}/);
  await page.getByRole('button', { name: 'Cancel revision' }).click();
  await expect(comparisonForm).not.toHaveAttribute('data-parent-id');
  await revise.click();
  await expect(comparisonForm).toHaveAttribute('data-parent-id', /[a-f0-9]{32}/);
  await page.locator('#investigation-form input[name="title"]').fill('Other invented case');
  await page.locator('#investigation-form button').click();
  await expect(page.locator('#investigation-select option:checked')).toHaveText('Other invented case');
  await expect(comparisonForm).not.toHaveAttribute('data-parent-id');
  expect(remoteRequests).toEqual([]);
});

test('official capture, rule approval, clue comparison and visit', async ({ page }) => {
  test.setTimeout(120_000);
  const eventually = expect.configure({ timeout: 20_000 });
  const outbound: string[] = [];
  page.on('request', item => { if (!item.url().startsWith(base) && !item.url().startsWith('blob:')) outbound.push(item.url()); });
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto(base);
  await page.locator('#access-code').fill(accessCode);
  await page.getByRole('button', { name: 'Open workspace' }).click();
  await page.locator('#investigation-form input[name="title"]').fill('Invented official workspace');
  await page.locator('#investigation-form button').click();
  await eventually(page.getByRole('heading', { name: 'Official', exact: true })).toBeVisible();

  const dialog = page.locator('#official-dialog');
  const add = page.locator('#official-add');
  await add.click();
  await dialog.getByRole('button', { name: 'Capture', exact: true }).click();
  await dialog.getByLabel('Title', { exact: true }).fill('Invented official bulletin');
  await dialog.getByLabel('Trust level for a new source').selectOption('official_site');
  await dialog.getByLabel('Paste capture text').fill('The invented map is current.\nOld invented notice.');
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  const passage = page.getByLabel('Select a passage');
  await eventually(passage).toBeVisible();
  await passage.evaluate((element: HTMLTextAreaElement) => element.setSelectionRange(0, element.value.indexOf('\n')));
  await page.getByRole('button', { name: 'Fact', exact: true }).click();
  await eventually(dialog.getByLabel('Exact excerpt')).toHaveValue('The invented map is current.');
  await eventually(dialog.getByLabel('Publish this sourced fact for linking')).toBeChecked();
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  await eventually(page.getByRole('heading', { name: 'The invented map is current.' })).toBeVisible();

  await page.getByRole('button', { name: 'Map', exact: true }).click();
  await page.getByRole('button', { name: 'Drop pin' }).click();
  const map = page.locator('#places-map');
  const box = (await map.boundingBox())!;
  await map.click({ position: { x: box.width / 2, y: box.height / 2 } });
  await dialog.getByLabel('Place title').fill('Invented pin');
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  await eventually(page.locator('.official-check-card').first()).toContainText('Unknown');
  await page.getByRole('button', { name: 'Official', exact: true }).click();

  await page.getByRole('button', { name: 'Draft rule' }).click();
  await dialog.getByLabel('Rule title').fill('Invented search map');
  await dialog.getByLabel('Official fact').selectOption({ label: 'The invented map is current.' });
  await dialog.getByLabel('Reviewed GeoJSON geometry for map, exclusion, or distance').fill(JSON.stringify({
    type: 'Polygon', coordinates: [[[-100, 33], [-90, 33], [-90, 42], [-100, 42], [-100, 33]]],
  }));
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByRole('button', { name: 'Review and approve' }).click();
  await dialog.getByLabel('What did you verify in the citation and geometry?').fill('Checked the invented bulletin and polygon.');
  await dialog.getByRole('button', { name: 'Approve and re-check places' }).click();
  await eventually(page.locator('.official-changes')).toContainText('Unknown → Pass');

  await page.getByRole('button', { name: 'Library', exact: true }).click();
  await page.getByRole('button', { name: 'Drop files or add a capture' }).click();
  await dialog.getByLabel('Paste capture text').fill('The invented map is current.\nUpdated invented notice.');
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  await eventually(page.locator('.official-diff.added')).toContainText('Updated invented notice.');
  await eventually(page.locator('.official-diff.removed')).toContainText('Old invented notice.');

  await page.getByRole('button', { name: 'Clues', exact: true }).click();
  await page.getByRole('button', { name: 'Add clue' }).click();
  await dialog.getByLabel('Clue title').fill('Invented clue');
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  for (const title of ['Invented reading A', 'Invented reading B']) {
    await page.getByRole('button', { name: 'Add idea' }).click();
    await dialog.getByLabel('Your reading').fill(title);
    await dialog.getByLabel('What would rule it out?').fill('Compare to the invented map.');
    await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  }
  const reading = page.locator('.official-idea-card').filter({ hasText: 'Invented reading A' });
  await reading.getByRole('button', { name: 'Link fact' }).click();
  await dialog.getByLabel('Published fact').selectOption({ label: 'The invented map is current.' });
  await dialog.getByLabel('Relationship').selectOption('challenges');
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  await eventually(reading).toContainText('The invented map is current.');

  await page.getByRole('button', { name: 'Map', exact: true }).click();
  await eventually(page.locator('.official-check-card').first()).toContainText('Pass');
  await page.getByRole('button', { name: 'Link idea' }).click();
  await eventually(dialog.getByRole('heading', { name: 'Link a place to an idea' })).toBeVisible();
  await dialog.locator('select[name="idea_id"]').selectOption({ label: 'Invented reading A' });
  await dialog.getByRole('button', { name: 'Save', exact: true }).click();
  await page.getByRole('button', { name: 'Trip checklist and visit log' }).click();
  await dialog.getByLabel('Search map and exclusions · Pass').check();
  await dialog.getByLabel('Visit date').fill('2026-01-04');
  await dialog.getByLabel('Route taken').fill('Invented path');
  await dialog.getByLabel('What you covered').fill('Invented window');
  await dialog.getByRole('button', { name: 'Log visit' }).click();
  await eventually(page.getByText('2026-01-04 · Nothing found')).toBeVisible();
  const [download] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('button', { name: 'Selected place KML' }).click(),
  ]);
  expect(readFileSync((await download.path())!, 'utf8')).toContain('Invented pin');
  expect(outbound).toEqual([]);
});
