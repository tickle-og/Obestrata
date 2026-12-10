import { GeoWorkspace, revalidateGeography } from './geo.js';
import { ProbabilityWorkspace } from './probability.js';
import { OfficialWorkspace } from './official.js';

type RecordRow = { id: string; [key: string]: unknown };
type Investigation = RecordRow & { title: string; objective: string; archived_at: number | null };
type Source = RecordRow & { title: string; creator: string; locator: string; acquisition_method: string };
type Asset = RecordRow & { original_filename: string; mime_type: string; sha256: string; size: number; source_id: string };
type Evidence = RecordRow & { title: string; classification: string; kind: string; provenance_note: string; source_id: string; asset_id: string };
type Hypothesis = RecordRow & { statement: string; test_criteria: string };
type Link = RecordRow & { evidence_id: string; hypothesis_id: string; relation: string };
type Annotation = RecordRow & { annotation_id: string; version: number; region: string; title: string; note: string; correlation_note: string; kind: string; proposed_effect: string; source_id: string; evidence_id: string | null; hypothesis_id: string | null; review_state: string; needs_revalidation: boolean; exclusion_offered: boolean };
type AnnotationDetail = { latest: Annotation & { geometry_json: string }; review_state: string; projected_geometry: { type: string; coordinates?: unknown }; revisions: Annotation[]; reviews: { decision: string; note: string; created_at: number }[] };
type ImportRow = RecordRow & { original_filename: string; size: number; sha256: string | null; latest_review: { decision: string; note: string } | null };
type AuditRow = RecordRow & { action: string; entity_type: string; entity_id: string; created_at: number };
type HistoryRow = RecordRow & { action: string; entity_type: string; entity_id: string; before_json: string | null; after_json: string | null; created_at: number };
type EditField = { name: string; label: string; element?: 'textarea' | 'select'; max?: number; optional?: boolean; options?: { value: string; label: string }[] };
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
let annotations: Annotation[] = [];
const reviewDrafts = new Map<string, { decision: string; note: string }>();
let imports: ImportRow[] = [];
let audit: AuditRow[] = [];
let auditPage = 0;
let recordHistory: HistoryRow[] = [];
let historyPage = 0;
let editTarget: { path: string; row: RecordRow; fields: EditField[] } | null = null;
let busyDepth = 0;
let legacyNeedsRefresh = false;

function localFetch(path: string, options: RequestInit = {}) {
  const headers = new Headers(options.headers);
  headers.set('X-BME-Token', token);
  return fetch(path, { ...options, headers });
}
async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await localFetch(path, options);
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
      for (const choice of field.options || []) {
        const option = document.createElement('option'); option.value = choice.value; option.textContent = choice.label; select.append(option);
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
function recordList(id: string, rows: RecordRow[], describe: (row: RecordRow) => string[], kind: string, fields: EditField[]) {
  const target = el<HTMLElement>(id); target.replaceChildren();
  if (!rows.length) { addText(target, 'None yet.', 'small'); return; }
  for (const row of rows) {
    const item = document.createElement('div'); item.className = 'record';
    const details = describe(row);
    addText(item, details[0], 'strong');
    for (const detail of details.slice(1)) addText(item, detail, 'small');
    const controls = document.createElement('div'); controls.className = 'actions';
    const noun = ({ sources: 'source', evidence: 'evidence entry', hypotheses: 'idea', links: 'connection' } as Record<string, string>)[kind] || 'record';
    action(controls, 'Edit', () => openEdit(`Edit ${noun}`, `${base()}/${kind}/${row.id}`, row, fields), true);
    const blockers = (row.deletion_blockers as string[] | undefined) ?? [];
    if (blockers.length) addText(item, `Deletion blocked by ${blockers.join(', ')}.`, 'small');
    else action(controls, kind === 'links' ? 'Remove link' : 'Delete', () => removeRecord(kind, row), true);
    item.append(controls); target.append(item);
  }
}
async function removeRecord(kind: string, row: RecordRow) {
  const noun = { sources: 'source', evidence: 'evidence entry', hypotheses: 'idea', links: 'connection' }[kind] || 'record';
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
async function refreshInvestigations(previous = selected.value) {
  investigations = await request<Investigation[]>('/api/investigations');
  choices('investigation-select', investigations.filter(row => row.archived_at === null), row => String(row.title));
  selected.value = investigations.some(row => row.id === previous && row.archived_at === null) ? previous : '';
  renderArchived();
  await refreshWorkspace();
}
const sourceFields: EditField[] = [
  { name: 'title', label: 'Source name', max: 300 }, { name: 'creator', label: 'Who made it?', max: 300, optional: true },
  { name: 'locator', label: 'Where can it be found?', max: 1000, optional: true },
  { name: 'acquisition_method', label: 'How did you get it?', max: 500 },
];
const namedChoices = (pairs: [string, string][]) => pairs.map(([value, label]) => ({ value, label }));
const kindNames: Record<string, string> = { unknown: 'Not known yet', fact: 'Checked fact', observation: 'What was observed', inference: 'Reasoned conclusion', speculation: 'Possible explanation', contradiction: 'Conflicting information', disproven: 'Shown to be false' };
const classNames: Record<string, string> = { synthetic: 'Invented example', public: 'Public', internal: 'Internal', confidential: 'Confidential', restricted: 'Restricted' };
const evidenceFields: EditField[] = [
  { name: 'title', label: 'Entry name', max: 300 },
  { name: 'classification', label: 'Who can handle it?', element: 'select', options: namedChoices(Object.entries(classNames)) },
  { name: 'kind', label: 'What is known?', element: 'select', options: namedChoices(Object.entries(kindNames)) },
  { name: 'provenance_note', label: 'How is this tied to the original?', element: 'textarea', max: 2000 },
];
const hypothesisFields: EditField[] = [
  { name: 'statement', label: 'What is the idea?', element: 'textarea', max: 2000 },
  { name: 'test_criteria', label: 'How would you check it?', element: 'textarea', max: 2000 },
];
const linkFields: EditField[] = [{ name: 'relation', label: 'How does it relate?', element: 'select', options: namedChoices([['supports', 'Supports the idea'], ['contradicts', 'Challenges the idea']]) }];
function updateEvidenceAssets() {
  const sourceId = el<HTMLSelectElement>('evidence-source').value;
  choices('evidence-asset', assets.filter(row => row.source_id === sourceId), row => String(row.original_filename));
}
function selectView(name: string, writeHash = true) {
  if (!document.getElementById(`view-${name}`)) name = 'overview';
  if (writeHash && window.location.hash !== '#' + (name === 'overview' ? 'official' : name)) {
    window.location.hash = name === 'overview' ? 'official' : name;
  }
  el<HTMLDetailsElement>('advanced-menu').open = false;
  if (legacyNeedsRefresh && ['sources', 'evidence', 'map', 'review'].includes(name)) {
    legacyNeedsRefresh = false;
    void refreshWorkspace().catch(showError);
  }
  document.querySelectorAll<HTMLElement>('.workspace-view').forEach(view => { view.hidden = view.id !== `view-${name}`; });
  document.querySelectorAll<HTMLButtonElement>('.workspace-nav button').forEach(button => {
    if (button.dataset.view === name) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  });
}
document.querySelectorAll<HTMLButtonElement>('.workspace-nav [data-view]').forEach(button => button.addEventListener('click', () => selectView(button.dataset.view || 'overview')));
function selectHash() { selectView(window.location.hash.slice(1) || 'overview', false); }
window.addEventListener('hashchange', selectHash);
selectHash();

function updateAnnotationEvidence() {
  const sourceId = el<HTMLSelectElement>('annotation-source').value;
  choices('annotation-evidence', evidence.filter(row => row.source_id === sourceId), row => String(row.title));
}
function updateAnnotationEffect() {
  const kind = el<HTMLSelectElement>('annotation-form').querySelector<HTMLSelectElement>('[name="kind"]')!;
  const effect = el<HTMLSelectElement>('annotation-form').querySelector<HTMLSelectElement>('[name="proposed_effect"]')!;
  const excluded = effect.querySelector<HTMLOptionElement>('[value="exclude"]')!;
  excluded.disabled = kind.value === 'unknown' || kind.value === 'contradiction';
  if (excluded.disabled) effect.value = 'none';
}
function renderAnnotations() {
  const target = el<HTMLElement>('annotations-list'); target.replaceChildren();
  if (!annotations.length) { addText(target, 'No map notes yet. Add a source first, then describe an invented place.', 'small'); return; }
  for (const row of annotations) {
    const item = document.createElement('div'); item.className = 'record annotation-record';
    addText(item, row.title, 'strong');
    const region = row.region === 'conus' ? 'Lower 48 states' : 'Alaska';
    const reviewName = { unreviewed: 'Waiting for review', accept: 'Accepted', reject: 'Rejected', withdraw: 'Approval withdrawn' }[row.review_state] || row.review_state;
    addText(item, `${region} · Version ${row.version} · ${row.kind === 'claim' ? 'Claim to check' : row.kind === 'unknown' ? 'Missing information' : row.kind === 'contradiction' ? 'Conflicting information' : 'Observed'} · ${reviewName}`, 'small');
    addText(item, row.note, 'p');
    if (row.correlation_note) addText(item, `Possible overlap: ${row.correlation_note}`, 'small');
    addText(item, `Source: ${sources.find(source => source.id === row.source_id)?.title || 'Unknown'}${row.evidence_id ? ' · Linked to evidence' : ''}${row.hypothesis_id ? ' · Linked to an idea' : ''}`, 'small');
    if (row.proposed_effect === 'exclude') addText(item, 'Proposes leaving this area out of a future model. It has no effect until reviewed and selected in a new model.', 'small');
    const controls = document.createElement('div'); controls.className = 'actions';
    if (row.needs_revalidation) {
      action(controls, 'Re-validate map note', async () => {
        try {
          setBusy(true);
          const result = await revalidateGeography(request, `${base()}/annotations/${row.annotation_id}`);
          if (!result) return;
          await refreshWorkspace();
          setMessage('Re-validated map note saved. Review its new version before using it.');
        } catch (error) { showError(error); } finally { setBusy(false); }
      });
      item.append(controls); target.append(item);
      continue;
    }
    action(controls, 'Show on map', async () => {
      try {
        const detail = await request<AnnotationDetail>(`${base()}/annotations/${row.annotation_id}`);
        selectView('map'); geography.showAnnotation({ region: detail.latest.region, title: detail.latest.title, projected_geometry: detail.projected_geometry, review_state: detail.review_state });
      } catch (error) { showError(error); }
    }, true);
    action(controls, 'Make new version', async () => {
      try {
        const detail = await request<AnnotationDetail>(`${base()}/annotations/${row.annotation_id}`);
        const form = el<HTMLFormElement>('annotation-form');
        for (const [key, value] of Object.entries({ annotation_id: row.annotation_id, title: row.title, note: row.note, correlation_note: row.correlation_note, region: row.region, kind: row.kind, proposed_effect: row.proposed_effect, source_id: row.source_id, evidence_id: row.evidence_id || '', hypothesis_id: row.hypothesis_id || '', geojson: JSON.stringify(JSON.parse(detail.latest.geometry_json)) })) {
          const control = form.elements.namedItem(key) as HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement | null;
          if (control) control.value = String(value);
        }
        updateAnnotationEvidence(); (form.elements.namedItem('evidence_id') as HTMLSelectElement).value = row.evidence_id || '';
        updateAnnotationEffect(); el<HTMLElement>('save-annotation').textContent = 'Save new version'; el<HTMLElement>('cancel-annotation').hidden = false;
        form.scrollIntoView({ behavior: 'smooth', block: 'start' });
      } catch (error) { showError(error); }
    }, true);
    if (row.exclusion_offered) addText(item, 'Available as a model exclusion while this version is accepted.', 'small');
    if (row.proposed_effect === 'exclude' && row.review_state === 'accept' && !row.exclusion_offered) action(controls, 'Offer as model exclusion', async () => {
      try {
        setBusy(true);
        await request(`${base()}/annotations/${row.annotation_id}/promote-exclusion`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
        row.exclusion_offered = true; renderAnnotations();
        await geography.refresh(selected.value); setMessage('Accepted area is available in the “areas to leave out” list. Create a new map model to use it.');
      } catch (error) { showError(error); } finally { setBusy(false); }
    });
    item.append(controls);
    const reviewForm = document.createElement('form'); reviewForm.className = 'annotation-review';
    const decisionLabel = document.createElement('label'); decisionLabel.textContent = 'Review decision';
    const decision = document.createElement('select'); decision.name = 'decision';
    for (const [value, label] of [['accept', 'Accept this version'], ['reject', 'Reject this version'], ['withdraw', 'Withdraw approval']]) {
      const option = document.createElement('option'); option.value = value; option.textContent = label; decision.append(option);
    }
    decisionLabel.append(decision); reviewForm.append(decisionLabel);
    const noteLabel = document.createElement('label'); noteLabel.textContent = 'Why?';
    const note = document.createElement('textarea'); note.name = 'note'; note.required = true; note.maxLength = 2000; noteLabel.append(note); reviewForm.append(noteLabel);
    const draft = reviewDrafts.get(row.id);
    if (draft) { decision.value = draft.decision; note.value = draft.note; }
    const saveDraft = () => reviewDrafts.set(row.id, { decision: decision.value, note: note.value });
    decision.addEventListener('change', saveDraft); note.addEventListener('input', saveDraft);
    const submit = document.createElement('button'); submit.textContent = 'Record decision'; reviewForm.append(submit);
    reviewForm.addEventListener('submit', async event => {
      event.preventDefault();
      try {
        setBusy(true);
        await request(`${base()}/annotations/${row.annotation_id}/reviews`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision: decision.value, note: note.value }) });
        reviewDrafts.delete(row.id);
        await refreshWorkspace(); setMessage('Review decision saved with the map note version.');
      } catch (error) { showError(error); } finally { setBusy(false); }
    });
    item.append(reviewForm); target.append(item);
  }
}
async function refreshWorkspace() {
  setBusy(true);
  try {
  const inv = selected.value;
  el<HTMLElement>('workspace').hidden = !inv;
  el<HTMLElement>('investigation-info').textContent = investigations.find(row => row.id === inv)?.objective || '';
  el<HTMLButtonElement>('edit-investigation').hidden = !inv;
  el<HTMLButtonElement>('archive-investigation').hidden = !inv;
  if (!inv) { await geography.refresh(''); await probability.refresh(''); await officialWorkspace.refresh(''); return; }
  const base = `/api/investigations/${inv}`;
  sources = await request<Source[]>(`${base}/sources`);
  assets = await request<Asset[]>(`${base}/assets`);
  evidence = await request<Evidence[]>(`${base}/evidence`);
  hypotheses = await request<Hypothesis[]>(`${base}/hypotheses`);
  links = await request<Link[]>(`${base}/links`);
  annotations = await request<Annotation[]>(`${base}/annotations`);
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
  choices('annotation-source', sources, row => String(row.title));
  choices('annotation-hypothesis', hypotheses, row => String(row.statement));
  updateAnnotationEvidence();
  renderAnnotations();
  recordList('sources-list', sources, record => {
    const row = record as Source;
    return [row.title, `Creator: ${row.creator || 'not recorded'}`, `Locator: ${row.locator || 'not recorded'}`, `Acquired: ${row.acquisition_method}`];
  }, 'sources', sourceFields);
  const assetList = el<HTMLElement>('assets-list'); assetList.replaceChildren();
  for (const row of assets) {
    const item = document.createElement('p');
    addText(item, `${row.original_filename} · ${row.size} bytes`, 'strong');
    addText(item, `Source: ${sources.find(source => source.id === row.source_id)?.title || 'Unknown'}`, 'small');
    const details = document.createElement('details'); addText(details, 'File type and integrity details', 'summary');
    addText(details, `File type: ${row.mime_type} · SHA-256: ${row.sha256}`, 'small'); item.append(details);
    const button = document.createElement('button'); button.type = 'button'; button.textContent = 'Check saved file';
    button.addEventListener('click', async () => {
      try { const result = await request<{matches:boolean}>(`${base}/assets/${row.id}/verify`); setMessage(result.matches ? 'Saved file matches the original record.' : 'Warning: saved file is missing or has changed.'); }
      catch (error) { showError(error); }
    }); item.append(button);
    action(item, 'Open saved file', () => { void openAsset(`${base}/assets/${row.id}/content`, row); }, true);
    assetList.append(item);
  }
  if (!assets.length) addText(assetList, 'None yet.', 'small');
  recordList('evidence-list', evidence, record => {
    const row = record as Evidence;
    return [row.title, `${classNames[row.classification] || row.classification} · ${kindNames[row.kind] || row.kind}`, `Source: ${sources.find(source => source.id === row.source_id)?.title || 'Unknown'} · File: ${assets.find(asset => asset.id === row.asset_id)?.original_filename || 'Unknown'}`, `Connection to original: ${row.provenance_note}`];
  }, 'evidence', evidenceFields);
  recordList('hypotheses-list', hypotheses, record => {
    const row = record as Hypothesis;
    return [row.statement, `How to check it: ${row.test_criteria}`];
  }, 'hypotheses', hypothesisFields);
  recordList('links-list', links, record => {
    const row = record as Link;
    return [`${evidence.find(e => e.id === row.evidence_id)?.title || 'Evidence'} ${row.relation === 'supports' ? 'supports' : 'challenges'} ${hypotheses.find(h => h.id === row.hypothesis_id)?.statement || 'the idea'}`];
  }, 'links', linkFields);
  list('imports-list', imports.map(row => `${row.original_filename} · ${row.size} bytes · ${row.sha256 ? 'sealed' : 'incomplete'} · ${row.latest_review ? `${row.latest_review.decision}: ${row.latest_review.note}` : 'not yet reviewed'}`));
  renderAudit();
  renderHistory();
  await geography.refresh(inv);
  await probability.refresh(inv);
  await officialWorkspace.refresh(inv);
  } finally { setBusy(false); }
}
const assetDialog = el<HTMLDialogElement>('asset-dialog');
let assetUrl = '';
assetDialog.addEventListener('close', () => {
  if (assetUrl) URL.revokeObjectURL(assetUrl);
  assetUrl = '';
  el<HTMLElement>('asset-preview').replaceChildren();
  el<HTMLAnchorElement>('asset-download').removeAttribute('href');
});
async function openAsset(path: string, row: Asset) {
  try {
    setBusy(true);
    const response = await localFetch(path);
    if (!response.ok) throw new Error((await response.json()).error);
    const bytes = await response.blob();
    const isImage = row.mime_type === 'image/png' || row.mime_type === 'image/jpeg';
    const preview = el<HTMLElement>('asset-preview');
    assetUrl = URL.createObjectURL(isImage ? bytes.slice(0, bytes.size, row.mime_type) : bytes);
    if (isImage) {
      const image = document.createElement('img');
      image.src = assetUrl; image.alt = row.original_filename;
      image.addEventListener('error', () => addText(preview, 'Image preview unavailable.', 'p'), { once: true });
      preview.append(image);
    } else if (row.mime_type === 'text/plain') {
      const limit = 256 * 1024;
      addText(preview, await bytes.slice(0, limit).text(), 'pre');
      if (bytes.size > limit) addText(preview, 'Preview shortened. Download the original to read the full file.', 'p');
    }
    el<HTMLElement>('asset-title').textContent = row.original_filename;
    const download = el<HTMLAnchorElement>('asset-download');
    download.href = assetUrl; download.download = row.original_filename;
    assetDialog.showModal();
  } catch (error) { showError(error); }
  finally { setBusy(false); }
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
      const created = await request<{ id: string }>(path(), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
      });
      form.reset();
      if (formId === 'investigation-form') {
        selectView('overview');
        await refreshInvestigations(created.id);
      } else {
        await refreshInvestigations();
      }
      setMessage('Saved.');
    } catch (error) { showError(error); }
    finally { setBusy(false); }
  });
}
const field = (data: FormData, name: string) => String(data.get(name) || '');
const base = () => `/api/investigations/${selected.value}`;
const geography = new GeoWorkspace(request, () => selected.value, setMessage, setBusy);
const officialRequest = <T>(path: string, options?: RequestInit) => {
  if (options?.method === 'POST') legacyNeedsRefresh = true;
  return request<T>(path, options);
};
const officialWorkspace = new OfficialWorkspace(officialRequest, localFetch, selectView, setMessage, capture => {
  void openAsset(`${base()}/assets/${capture.asset_id}/content`, { ...capture, id: capture.asset_id });
});
const probability = new ProbabilityWorkspace(request, () => selected.value, setMessage, setBusy,
  (modelId, geographicId) => geography.showProbabilityModel(modelId, geographicId));
window.addEventListener('bme:map-models-changed', () => { void probability.refresh(selected.value).catch(showError); });
el<HTMLSelectElement>('annotation-source').addEventListener('change', updateAnnotationEvidence);
el<HTMLSelectElement>('annotation-form').querySelector<HTMLSelectElement>('[name="kind"]')!.addEventListener('change', updateAnnotationEffect);
el<HTMLButtonElement>('cancel-annotation').addEventListener('click', () => {
  const form = el<HTMLFormElement>('annotation-form'); form.reset();
  (form.elements.namedItem('annotation_id') as HTMLInputElement).value = '';
  el<HTMLElement>('save-annotation').textContent = 'Save map note';
  el<HTMLElement>('cancel-annotation').hidden = true;
  updateAnnotationEvidence(); updateAnnotationEffect();
});
el<HTMLFormElement>('annotation-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget as HTMLFormElement;
  const data = new FormData(form);
  try {
    const geojson = JSON.parse(field(data, 'geojson'));
    const annotationId = field(data, 'annotation_id');
    const payload = { title: field(data, 'title'), note: field(data, 'note'), correlation_note: field(data, 'correlation_note'), region: field(data, 'region'),
      kind: field(data, 'kind'), proposed_effect: field(data, 'proposed_effect'), source_id: field(data, 'source_id'),
      evidence_id: field(data, 'evidence_id') || null, hypothesis_id: field(data, 'hypothesis_id') || null, geojson };
    setBusy(true);
    await request(`${base()}/annotations${annotationId ? `/${annotationId}` : ''}`, {
      method: annotationId ? 'PATCH' : 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    });
    form.reset(); (form.elements.namedItem('annotation_id') as HTMLInputElement).value = '';
    el<HTMLElement>('save-annotation').textContent = 'Save map note'; el<HTMLElement>('cancel-annotation').hidden = true;
    await refreshWorkspace(); setMessage('Map note saved. Its current version is waiting for review.');
  } catch (error) { showError(error); } finally { setBusy(false); }
});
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
    const assetPath = `${base()}/assets`;
    const hash = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
    const sha256 = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
    const saved = await request<Asset[]>(assetPath);
    if (saved.some(row => row.sha256 === sha256) &&
        !window.confirm('A saved file in this investigation has the same SHA-256 hash. Save a separate original anyway?')) {
      setMessage('Duplicate upload canceled.'); return;
    }
    await request(assetPath, { method: 'POST', headers: { 'Content-Type': file.type || 'application/octet-stream', 'X-BME-Source': field(data, 'source_id'), 'X-BME-Filename': encodeURIComponent(file.name) }, body: file });
    form.reset(); await refreshWorkspace(); setMessage('Original file saved and checked.');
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
