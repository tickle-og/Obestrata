type RecordRow = { id: string; [key: string]: unknown };
type Investigation = RecordRow & { title: string; objective: string };
type Source = RecordRow & { title: string };
type Asset = RecordRow & { original_filename: string; sha256: string; size: number; source_id: string };
type Evidence = RecordRow & { title: string; classification: string; kind: string };
type Hypothesis = RecordRow & { statement: string };
type Link = RecordRow & { evidence_id: string; hypothesis_id: string; relation: string };
type ImportRow = RecordRow & { original_filename: string; size: number; sha256: string | null; latest_review: { decision: string; note: string } | null };
type AuditRow = RecordRow & { action: string; entity_type: string; entity_id: string; created_at: number };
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

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { ...options, headers: { ...(options.headers || {}), 'X-BME-Token': token } });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `Request failed (${response.status})`);
  return result as T;
}
function setMessage(value: string) { message.textContent = value; }
function setBusy(value: boolean) {
  el<HTMLElement>('application').querySelectorAll<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement | HTMLButtonElement>('input,select,textarea,button')
    .forEach(control => { control.disabled = value; });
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
async function refreshInvestigations() {
  const previous = selected.value;
  investigations = await request<Investigation[]>('/api/investigations');
  choices('investigation-select', investigations, row => String(row.title));
  selected.value = investigations.some(row => row.id === previous) ? previous : '';
  await refreshWorkspace();
}
async function refreshWorkspace() {
  setBusy(true);
  try {
  const inv = selected.value;
  el<HTMLElement>('workspace').hidden = !inv;
  el<HTMLElement>('investigation-info').textContent = investigations.find(row => row.id === inv)?.objective || '';
  if (!inv) return;
  const base = `/api/investigations/${inv}`;
  sources = await request<Source[]>(`${base}/sources`);
  assets = await request<Asset[]>(`${base}/assets`);
  evidence = await request<Evidence[]>(`${base}/evidence`);
  hypotheses = await request<Hypothesis[]>(`${base}/hypotheses`);
  links = await request<Link[]>(`${base}/links`);
  imports = await request<ImportRow[]>(`${base}/imports`);
  auditPage = 0;
  audit = await request<AuditRow[]>(`${base}/audit?page=0`);
  choices('asset-source', sources, row => String(row.title));
  choices('evidence-source', sources, row => String(row.title));
  choices('evidence-asset', assets, row => String(row.original_filename));
  choices('link-evidence', evidence, row => String(row.title));
  choices('link-hypothesis', hypotheses, row => String(row.statement));
  choices('review-import', imports, row => String(row.original_filename));
  list('sources-list', sources.map(row => `${row.title} · ${row.id.slice(0, 8)}`));
  const assetList = el<HTMLElement>('assets-list'); assetList.replaceChildren();
  for (const row of assets) {
    const item = document.createElement('p');
    addText(item, `${row.original_filename} · ${row.size} bytes`, 'strong');
    addText(item, `SHA-256: ${row.sha256}`, 'small');
    const button = document.createElement('button'); button.type = 'button'; button.textContent = 'Verify original';
    button.addEventListener('click', async () => {
      try { const result = await request<{matches:boolean}>(`${base}/assets/${row.id}/verify`); setMessage(result.matches ? 'Original checksum matches.' : 'WARNING: Original checksum mismatch or missing file.'); }
      catch (error) { showError(error); }
    }); item.append(button); assetList.append(item);
  }
  if (!assets.length) addText(assetList, 'None yet.', 'small');
  list('evidence-list', evidence.map(row => `${row.title} · ${row.classification} · ${row.kind}`));
  list('hypotheses-list', hypotheses.map(row => row.statement));
  list('links-list', links.map(row => `${evidence.find(e => e.id === row.evidence_id)?.title || 'Evidence'} ${row.relation} ${hypotheses.find(h => h.id === row.hypothesis_id)?.statement || 'hypothesis'}`));
  list('imports-list', imports.map(row => `${row.original_filename} · ${row.size} bytes · ${row.sha256 ? 'sealed' : 'incomplete'} · ${row.latest_review ? `${row.latest_review.decision}: ${row.latest_review.note}` : 'not yet reviewed'}`));
  renderAudit();
  } finally { setBusy(false); }
}
function renderAudit() {
  list('audit-list', audit.map(row => `${new Date(row.created_at * 1000).toLocaleString()} · ${row.action} · ${row.entity_type} ${row.entity_id.slice(0, 8)}`));
  el<HTMLElement>('older-audit').hidden = audit.length === 0 || audit.length % 100 !== 0;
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
