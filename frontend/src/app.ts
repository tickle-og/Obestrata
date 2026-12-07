import { GeoWorkspace } from './geo.js';

type RecordRow = { id: string; [key: string]: unknown };
type Investigation = RecordRow & { title: string; objective: string; archived_at: number | null };
type Source = RecordRow & { title: string; creator: string; locator: string; acquisition_method: string };
type Asset = RecordRow & { original_filename: string; mime_type: string; sha256: string; size: number; source_id: string };
type Evidence = RecordRow & { title: string; classification: string; kind: string; provenance_note: string; source_id: string; asset_id: string };
type Hypothesis = RecordRow & { statement: string; test_criteria: string };
type Link = RecordRow & { evidence_id: string; hypothesis_id: string; relation: string };
type ImportRow = RecordRow & { original_filename: string; size: number; sha256: string | null; latest_review: { decision: string; note: string } | null };
type AuditRow = RecordRow & { action: string; entity_type: string; entity_id: string; created_at: number };
type HistoryRow = RecordRow & { action: string; entity_type: string; entity_id: string; before_json: string | null; after_json: string | null; created_at: number };
type EditField = { name: string; label: string; element?: 'textarea' | 'select'; max?: number; optional?: boolean; options?: string[] };
let token = '';
const el = <T extends HTMLElement>(id: string): T => document.getElementById(id) as T;
const message = el<HTMLElement>('message');
const selected = el<HTMLSelectElement>('investigation-select');
let investigations: Investigation[] = [];
let sources: Source[] = [];
let assets: Asset[] = [];
let evidence: Evidence[] = [];
let hypotheses: Hypothesis[] = [];
let links: Link[] = [];
let imports: ImportRow[] = [];
let audit: AuditRow[] = [];
let auditPage = 0;
let recordHistory: HistoryRow[] = [];
let historyPage = 0;
let editTarget: { path: string; row: RecordRow; fields: EditField[] } | null = null;
let busyDepth = 0;

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { ...options, headers: { ...(options.headers || {}), 'X-BME-Token': token } });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `Request failed (${response.status})`);
  return result as T;
}
function setMessage(value: string) { message.textContent = value; }
function setBusy(value: boolean) {
  busyDepth = Math.max(0, busyDepth + (value ? 1 : -1));
  el<HTMLElement>('application').querySelectorAll<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement | HTMLButtonElement>('input,select,textarea,button')
    .forEach(control => { control.disabled = busyDepth > 0; });
}
function addText(parent: HTMLElement, text: string, tag = 'span') {
  const child = document.createElement(tag); child.textContent = text; parent.append(child); return child;
}
function list(id: string, values: string[]) {
  const target = el<HTMLElement>(id); target.replaceChildren();
  if (!values.length) { addText(target, 'None yet.', 'small'); return; }
  const ul = document.createElement('ul');
  for (const value of values) addText(ul, value, 'li');
  target.append(ul);
}
function choices(id: string, rows: RecordRow[], label: (row: RecordRow) => string) {
  const select = el<HTMLSelectElement>(id); select.replaceChildren();
  const blank = document.createElement('option'); blank.value = ''; blank.textContent = 'Choose…'; select.append(blank);
  for (const row of rows) { const option = document.createElement('option'); option.value = row.id; option.textContent = label(row); select.append(option); }
}
function action(parent: HTMLElement, label: string, handler: () => void, secondary = false) {
  const button = document.createElement('button'); button.type = 'button'; button.textContent = label;
  if (secondary) button.className = 'secondary';
  button.addEventListener('click', handler); parent.append(button);
}
function openEdit(title: string, path: string, row: RecordRow, fields: EditField[]) {
  editTarget = { path, row, fields };
  el<HTMLElement>('edit-title').textContent = title;
  const container = el<HTMLElement>('edit-fields'); container.replaceChildren();
  for (const field of fields) {
    const label = document.createElement('label'); label.textContent = field.label;
    let input: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;
    if (field.element === 'textarea') input = document.createElement('textarea');
    else if (field.element === 'select') {
      const select = document.createElement('select');
      for (const value of field.options || []) {
        const option = document.createElement('option'); option.value = value; option.textContent = value; select.append(option);
      }
      input = select;
    } else input = document.createElement('input');
    input.name = field.name; input.value = String(row[field.name] ?? '');
    input.required = !field.optional;
    if (field.max && !(input instanceof HTMLSelectElement)) input.maxLength = field.max;
    label.append(input); container.append(label);
  }
  el<HTMLDialogElement>('edit-dialog').showModal();
}
function recordList(id: string, rows: RecordRow[], describe: (row: RecordRow) => string[], kind: string, fields: EditField[], canDelete: (row: RecordRow) => boolean) {
  const target = el<HTMLElement>(id); target.replaceChildren();
  if (!rows.length) { addText(target, 'None yet.', 'small'); return; }
  for (const row of rows) {
    const item = document.createElement('div'); item.className = 'record';
    const details = describe(row);
    addText(item, details[0], 'strong');
    for (const detail of details.slice(1)) addText(item, detail, 'small');
    const controls = document.createElement('div'); controls.className = 'actions';
    const noun = ({ sources: 'source', evidence: 'evidence', hypotheses: 'hypothesis', links: 'relationship' } as Record<string, string>)[kind] || 'record';
    action(controls, 'Edit', () => openEdit(`Edit ${noun}`, `${base()}/${kind}/${row.id}`, row, fields), true);
    if (canDelete(row)) action(controls, kind === 'links' ? 'Remove link' : 'Delete', () => removeRecord(kind, row), true);
    else addText(item, 'Deletion is blocked while another record or original file refers to this entry.', 'small');
    item.append(controls); target.append(item);
  }
}
async function removeRecord(kind: string, row: RecordRow) {
  const noun = { sources: 'source', evidence: 'evidence', hypotheses: 'hypothesis', links: 'relationship' }[kind] || 'record';
  if (!window.confirm(`Delete this ${noun}? Its current row will be removed; the audit and change history will remain.`)) return;
  try {
    setBusy(true);
    await request(`${base()}/${kind}/${row.id}`, { method: 'DELETE' });
    await refreshWorkspace(); setMessage(`${noun} removed.`);
  } catch (error) { showError(error); }
  finally { setBusy(false); }
}
function renderArchived() {
  const target = el<HTMLElement>('archived-list'); target.replaceChildren();
  const rows = investigations.filter(row => row.archived_at !== null);
  if (!rows.length) { addText(target, 'None.', 'small'); return; }
  for (const row of rows) {
    const item = document.createElement('div'); item.className = 'record';
    addText(item, row.title, 'strong');
    action(item, 'Restore', async () => {
      try {
        setBusy(true);
        await request(`/api/investigations/${row.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ archived: false }) });
        await refreshInvestigations(); selected.value = row.id; await refreshWorkspace(); setMessage('Investigation restored.');
      } catch (error) { showError(error); }
      finally { setBusy(false); }
    }, true);
    target.append(item);
  }
}
async function refreshInvestigations() {
  const previous = selected.value;
  investigations = await request<Investigation[]>('/api/investigations');
  choices('investigation-select', investigations.filter(row => row.archived_at === null), row => String(row.title));
  selected.value = investigations.some(row => row.id === previous && row.archived_at === null) ? previous : '';
  renderArchived();
  await refreshWorkspace();
}
const sourceFields: EditField[] = [
  { name: 'title', label: 'Title', max: 300 }, { name: 'creator', label: 'Creator', max: 300, optional: true },
  { name: 'locator', label: 'Locator or URL', max: 1000, optional: true },
  { name: 'acquisition_method', label: 'Acquisition method', max: 500 },
];
const evidenceFields: EditField[] = [
  { name: 'title', label: 'Title', max: 300 },
  { name: 'classification', label: 'Classification', element: 'select', options: ['synthetic', 'public', 'internal', 'confidential', 'restricted'] },
  { name: 'kind', label: 'Evidence kind', element: 'select', options: ['unknown', 'fact', 'observation', 'inference', 'speculation', 'contradiction', 'disproven'] },
  { name: 'provenance_note', label: 'Provenance note', element: 'textarea', max: 2000 },
];
const hypothesisFields: EditField[] = [
  { name: 'statement', label: 'Statement', element: 'textarea', max: 2000 },
  { name: 'test_criteria', label: 'Test criteria', element: 'textarea', max: 2000 },
];
const linkFields: EditField[] = [{ name: 'relation', label: 'Relationship', element: 'select', options: ['supports', 'contradicts'] }];
function updateEvidenceAssets() {
  const sourceId = el<HTMLSelectElement>('evidence-source').value;
  choices('evidence-asset', assets.filter(row => row.source_id === sourceId), row => String(row.original_filename));
}
async function refreshWorkspace() {
  setBusy(true);
  try {
  const inv = selected.value;
  el<HTMLElement>('workspace').hidden = !inv;
  el<HTMLElement>('investigation-info').textContent = investigations.find(row => row.id === inv)?.objective || '';
  el<HTMLButtonElement>('edit-investigation').hidden = !inv;
  el<HTMLButtonElement>('archive-investigation').hidden = !inv;
  if (!inv) { await geography.refresh(''); return; }
  const base = `/api/investigations/${inv}`;
  sources = await request<Source[]>(`${base}/sources`);
  assets = await request<Asset[]>(`${base}/assets`);
  evidence = await request<Evidence[]>(`${base}/evidence`);
  hypotheses = await request<Hypothesis[]>(`${base}/hypotheses`);
  links = await request<Link[]>(`${base}/links`);
  imports = await request<ImportRow[]>(`${base}/imports`);
  auditPage = 0;
  audit = await request<AuditRow[]>(`${base}/audit?page=0`);
  historyPage = 0;
  recordHistory = await request<HistoryRow[]>(`${base}/history?page=0`);
  choices('asset-source', sources, row => String(row.title));
  choices('evidence-source', sources, row => String(row.title));
  updateEvidenceAssets();
  choices('link-evidence', evidence, row => String(row.title));
  choices('link-hypothesis', hypotheses, row => String(row.statement));
  choices('review-import', imports, row => String(row.original_filename));
  recordList('sources-list', sources, record => {
    const row = record as Source;
    return [row.title, `Creator: ${row.creator || 'not recorded'}`, `Locator: ${row.locator || 'not recorded'}`, `Acquired: ${row.acquisition_method}`];
  }, 'sources', sourceFields, record => !assets.some(row => row.source_id === record.id) && !imports.some(row => row.source_id === record.id) && !evidence.some(row => row.source_id === record.id));
  const assetList = el<HTMLElement>('assets-list'); assetList.replaceChildren();
  for (const row of assets) {
    const item = document.createElement('p');
    addText(item, `${row.original_filename} · ${row.size} bytes`, 'strong');
    addText(item, `Source: ${sources.find(source => source.id === row.source_id)?.title || 'Unknown'} · MIME: ${row.mime_type}`, 'small');
    addText(item, `SHA-256: ${row.sha256}`, 'small');
    const button = document.createElement('button'); button.type = 'button'; button.textContent = 'Verify original';
    button.addEventListener('click', async () => {
      try { const result = await request<{matches:boolean}>(`${base}/assets/${row.id}/verify`); setMessage(result.matches ? 'Original checksum matches.' : 'WARNING: Original checksum mismatch or missing file.'); }
      catch (error) { showError(error); }
    }); item.append(button); assetList.append(item);
  }
  if (!assets.length) addText(assetList, 'None yet.', 'small');
  recordList('evidence-list', evidence, record => {
    const row = record as Evidence;
    return [row.title, `${row.classification} · ${row.kind}`, `Source: ${sources.find(source => source.id === row.source_id)?.title || 'Unknown'} · File: ${assets.find(asset => asset.id === row.asset_id)?.original_filename || 'Unknown'}`, `Provenance: ${row.provenance_note}`];
  }, 'evidence', evidenceFields, record => !links.some(row => row.evidence_id === record.id));
  recordList('hypotheses-list', hypotheses, record => {
    const row = record as Hypothesis;
    return [row.statement, `Test criteria: ${row.test_criteria}`];
  }, 'hypotheses', hypothesisFields, record => !links.some(row => row.hypothesis_id === record.id));
  recordList('links-list', links, record => {
    const row = record as Link;
    return [`${evidence.find(e => e.id === row.evidence_id)?.title || 'Evidence'} ${row.relation} ${hypotheses.find(h => h.id === row.hypothesis_id)?.statement || 'hypothesis'}`];
  }, 'links', linkFields, () => true);
  list('imports-list', imports.map(row => `${row.original_filename} · ${row.size} bytes · ${row.sha256 ? 'sealed' : 'incomplete'} · ${row.latest_review ? `${row.latest_review.decision}: ${row.latest_review.note}` : 'not yet reviewed'}`));
  renderAudit();
  renderHistory();
  await geography.refresh(inv);
  } finally { setBusy(false); }
}
function renderAudit() {
  list('audit-list', audit.map(row => `${new Date(row.created_at * 1000).toLocaleString()} · ${row.action} · ${row.entity_type} ${row.entity_id.slice(0, 8)}`));
  el<HTMLElement>('older-audit').hidden = audit.length === 0 || audit.length % 100 !== 0;
}
function renderHistory() {
  const target = el<HTMLElement>('history-list'); target.replaceChildren();
  if (!recordHistory.length) { addText(target, 'No edits or removals yet.', 'small'); }
  for (const row of recordHistory) {
    const details = document.createElement('details'); details.className = 'record';
    addText(details, `${new Date(row.created_at * 1000).toLocaleString()} · ${row.action} · ${row.entity_id.slice(0, 8)}`, 'summary');
    const before = document.createElement('pre'); before.textContent = `Before: ${row.before_json ? JSON.stringify(JSON.parse(row.before_json), null, 2) : 'none'}`;
    const after = document.createElement('pre'); after.textContent = `After: ${row.after_json ? JSON.stringify(JSON.parse(row.after_json), null, 2) : 'removed'}`;
    details.append(before, after); target.append(details);
  }
  el<HTMLButtonElement>('older-history').hidden = recordHistory.length === 0 || recordHistory.length % 100 !== 0;
}
function showError(error: unknown) { setMessage(error instanceof Error ? error.message : 'Operation failed'); }
function bindJson(formId: string, path: () => string, pick: (data: FormData) => object) {
  el<HTMLFormElement>(formId).addEventListener('submit', async event => {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    try {
      const payload = pick(new FormData(form));
      setBusy(true);
      await request(path(), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      form.reset(); await refreshInvestigations(); setMessage('Saved.');
    } catch (error) { showError(error); }
    finally { setBusy(false); }
  });
}
const field = (data: FormData, name: string) => String(data.get(name) || '');
const base = () => `/api/investigations/${selected.value}`;
const geography = new GeoWorkspace(request, () => selected.value, setMessage, setBusy);
bindJson('investigation-form', () => '/api/investigations', d => ({ title: field(d, 'title'), objective: field(d, 'objective') }));
bindJson('source-form', () => `${base()}/sources`, d => ({ title: field(d, 'title'), creator: field(d, 'creator'), locator: field(d, 'locator'), acquisition_method: field(d, 'acquisition_method') }));
bindJson('evidence-form', () => `${base()}/evidence`, d => ({ title: field(d, 'title'), source_id: field(d, 'source_id'), asset_id: field(d, 'asset_id'), classification: field(d, 'classification'), kind: field(d, 'kind'), provenance_note: field(d, 'provenance_note') }));
bindJson('hypothesis-form', () => `${base()}/hypotheses`, d => ({ statement: field(d, 'statement'), test_criteria: field(d, 'test_criteria') }));
bindJson('link-form', () => `${base()}/links`, d => ({ evidence_id: field(d, 'evidence_id'), hypothesis_id: field(d, 'hypothesis_id'), relation: field(d, 'relation') }));
bindJson('review-form', () => `${base()}/imports/${el<HTMLSelectElement>('review-import').value}/reviews`, d => ({ decision: field(d, 'decision'), note: field(d, 'note') }));
el<HTMLFormElement>('asset-form').addEventListener('submit', async event => {
  event.preventDefault(); const form = event.currentTarget as HTMLFormElement; const data = new FormData(form);
  const file = data.get('file');
  if (!(file instanceof File)) return;
  try {
    if (file.size > 20 * 1024 * 1024) throw new Error('File exceeds 20 MB limit');
    setBusy(true);
    await request(`${base()}/assets`, { method: 'POST', headers: { 'Content-Type': file.type || 'application/octet-stream', 'X-BME-Source': field(data, 'source_id'), 'X-BME-Filename': file.name }, body: file });
    form.reset(); await refreshWorkspace(); setMessage('Original imported and hashed.');
  } catch (error) { showError(error); }
  finally { setBusy(false); }
});
selected.addEventListener('change', () => { refreshWorkspace().catch(showError); });
el<HTMLSelectElement>('evidence-source').addEventListener('change', updateEvidenceAssets);
el<HTMLButtonElement>('edit-investigation').addEventListener('click', () => {
  const row = investigations.find(item => item.id === selected.value);
  if (row) openEdit('Edit investigation', `/api/investigations/${row.id}`, row,
    [{ name: 'title', label: 'Title', max: 300 }, { name: 'objective', label: 'Objective', element: 'textarea', max: 2000, optional: true }]);
});
el<HTMLButtonElement>('archive-investigation').addEventListener('click', async () => {
  const row = investigations.find(item => item.id === selected.value);
  if (!row || !window.confirm(`Remove “${row.title}” from the active list? All records and files will remain on disk, and you can restore the investigation here.`)) return;
  try {
    setBusy(true);
    await request(`/api/investigations/${row.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ archived: true }) });
    selected.value = ''; await refreshInvestigations(); setMessage('Investigation removed from the active list. Data was retained.');
  } catch (error) { showError(error); }
  finally { setBusy(false); }
});
el<HTMLButtonElement>('cancel-edit').addEventListener('click', () => { el<HTMLDialogElement>('edit-dialog').close(); editTarget = null; });
el<HTMLFormElement>('edit-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (!editTarget) return;
  const target = editTarget;
  const data = new FormData(event.currentTarget as HTMLFormElement);
  const payload = Object.fromEntries(target.fields.map(item => [item.name, field(data, item.name)]));
  try {
    setBusy(true);
    await request(target.path, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    el<HTMLDialogElement>('edit-dialog').close(); editTarget = null;
    await refreshInvestigations(); setMessage('Changes saved. Prior values are in record change history.');
  } catch (error) { showError(error); }
  finally { setBusy(false); }
});
el<HTMLButtonElement>('older-audit').addEventListener('click', async () => {
  try {
    setBusy(true);
    const batch = await request<AuditRow[]>(`${base()}/audit?page=${auditPage + 1}`);
    auditPage += 1;
    audit.push(...batch);
    renderAudit();
    if (!batch.length) el<HTMLElement>('older-audit').hidden = true;
  } catch (error) { showError(error); }
  finally { setBusy(false); }
});
el<HTMLButtonElement>('older-history').addEventListener('click', async () => {
  try {
    setBusy(true);
    const batch = await request<HistoryRow[]>(`${base()}/history?page=${historyPage + 1}`);
    historyPage += 1;
    recordHistory.push(...batch);
    renderHistory();
    if (!batch.length) el<HTMLButtonElement>('older-history').hidden = true;
  } catch (error) { showError(error); }
  finally { setBusy(false); }
});
async function initialize() {
  const health = await request<{ recovery: { recovered: number; pending: number; orphaned: number } }>('/api/health');
  await refreshInvestigations();
  const { recovered, pending, orphaned } = health.recovery;
  if (pending || orphaned) {
    setMessage(`Storage review needed: ${pending} interrupted import(s), ${orphaned} untracked file(s). Originals were retained. See the recovery instructions.`);
  } else if (recovered) {
    setMessage(`Recovered ${recovered} interrupted import(s). Verify the original checksums.`);
  }
}
el<HTMLFormElement>('access-form').addEventListener('submit', async event => {
  event.preventDefault();
  const input = el<HTMLInputElement>('access-code');
  token = input.value.trim();
  try {
    await initialize();
    input.value = '';
    el<HTMLElement>('access-message').textContent = '';
    el<HTMLElement>('access-panel').hidden = true;
    el<HTMLElement>('application').hidden = false;
  } catch (error) {
    token = '';
    el<HTMLElement>('access-message').textContent = error instanceof Error ? error.message : 'Access failed';
  }
});
