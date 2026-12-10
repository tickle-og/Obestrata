type Request = <T>(path: string, options?: RequestInit) => Promise<T>;
type Fetch = (path: string, options?: RequestInit) => Promise<Response>;
type Source = { id: string; title: string; trust: string; edition: string; creator: string; locator: string; acquisition_method: string; linked_from: string | null; link_note: string };
type Capture = { id: string; asset_id: string; source_id: string; original_filename: string; trust: string; edition: string; series: string; source_date: string; linked_from: string | null; link_note: string; mime_type: string; size: number; sha256: string; created_at: number };
type Fact = { id: string; source_id: string | null; capture_id: string | null; title: string; statement: string; excerpt: string; locator: string; source_date: string; category: string; published: number };
type Idea = { id: string; statement: string; test_criteria: string; clue_id: string | null; capture_id: string | null; excerpt: string | null; checkpoint_fact_id: string | null; checkpoint_reason: string | null };
type Clue = { id: string; title: string; prompt: string; solved_fact_id: string | null };
type Place = { id: string; title: string; region: string; geometry_json: string | null; capture_id: string | null; excerpt: string };
type Rule = { id: string; title: string; kind: string; region: string; fact_id: string; geometry_json: string | null; reviewed_at: number | null; review_note: string | null; changes_json: string | null };
type Check = { status: 'pass' | 'fail' | 'unknown'; reason: string; fact_id: string | null; rule_id: string | null; exclusion_fact_id?: string; checked_on?: string; source_title?: string; eligible_geometry?: Shape };
type Visit = { id: string; visited_on: string; route: string; coverage: string; conditions: string; outcome: string; checklist_json: string; track_json: string | null };
type Change = { place_id: string; title: string; check: string; before: string; after: string };
type State = {
  sources: Source[]; captures: Capture[]; facts: Fact[]; clues: Clue[]; ideas: Idea[]; places: Place[]; rules: Rule[];
  place_ideas: { place_id: string; idea_id: string }[];
  fact_links: { fact_id: string; idea_id: string; relation: string }[];
  active_rule_ids: string[];
  uncatalogued_originals: { id: string; source_id: string; original_filename: string }[];
};
type PlaceDetail = { place: Place; checks: Record<string, Check>; visits: Visit[] };
type CaptureDetail = { capture: Capture; text: string | null; previous_id: string | null; diff: { kind: string; text: string }[] };
type Position = [number, number];
type Bounds = [number, number, number, number];
type Shape = { type: string; coordinates?: unknown; geometries?: Shape[] };
type Field = { key: string; label: string; type?: 'textarea' | 'select' | 'date' | 'file' | 'check';
  options?: [string, string][]; value?: string; required?: boolean; multiple?: boolean; accept?: string; max?: number };
type Context = { capture?: Capture; excerpt?: string; locator?: string };
type MapMode = 'pin' | 'area';

const trust: Record<string, string> = {
  official_site: 'Official site', book_series: 'Book and series', creator: 'Creator elsewhere',
  community: 'Community', mine: 'Mine',
};
const categories: Record<string, string> = {
  statement: 'Statement', edition: 'Intentional edition difference', erratum: 'Published erratum',
  checkpoint: 'Checkpoint', solved: 'Reported solved',
};
const checks: Record<string, string> = {
  search: 'Search map and exclusions', ownership: 'Public ownership', access: 'Legal access',
  structure: 'Man-made structures', route: 'Route and equipment', distance: 'Property distance',
};
const kinds: Record<string, string> = { map: 'Search map', exclude: 'Search-map exclusion', ...checks };
delete kinds.search;
const regions: Record<string, string> = { conus: 'Lower 48 states', alaska: 'Alaska' };
const bounds: Record<string, Bounds> = { conus: [-125, 24, -66, 50], alaska: [-180, 50, -129, 72] };
const outcomes: Record<string, string> = { nothing_found: 'Nothing found', observation: 'Observation recorded', ended_early: 'Ended early' };
const empty = (): State => ({
  sources: [], captures: [], facts: [], clues: [], ideas: [], places: [], rules: [],
  place_ideas: [], fact_links: [], active_rule_ids: [], uncatalogued_originals: [],
});
const svgNS = 'http://www.w3.org/2000/svg';
const get = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const text = (tag: string, label: string, parent: HTMLElement, css = '') => {
  const child = document.createElement(tag); child.textContent = label; child.className = css; parent.append(child); return child;
};
const panel = (tag: string, parent: HTMLElement, css: string) => text(tag, '', parent, css);
const btn = (parent: HTMLElement, label: string, action: () => void, css = 'secondary') => {
  const button = text('button', label, parent, css) as HTMLButtonElement;
  button.type = 'button'; button.addEventListener('click', action); return button;
};
const str = (data: FormData, name: string) => String(data.get(name) || '');
const stamp = (seconds: number) => new Date(seconds * 1000).toLocaleDateString();
const statusName = (status: string) => status[0].toUpperCase() + status.slice(1);
const official = (capture?: Capture) => Boolean(capture && (capture.trust === 'official_site' || capture.linked_from));
const messageFor = (error: unknown) => error instanceof Error ? error.message : 'Local operation failed';

function input(parent: HTMLElement, field: Field) {
  const label = text('label', field.label, parent);
  let control: HTMLSelectElement | HTMLInputElement | HTMLTextAreaElement;
  if (field.type === 'select') {
    const select = document.createElement('select');
    for (const [value, title] of field.options || []) select.add(new Option(title, value));
    control = select;
  } else if (field.type === 'textarea') {
    control = document.createElement('textarea');
  } else {
    const element = document.createElement('input');
    element.type = field.type === 'check' ? 'checkbox' : field.type || 'text';
    if (field.type === 'check') { element.value = 'yes'; element.checked = field.value === 'yes'; }
    if (field.type === 'file') { element.multiple = Boolean(field.multiple); element.accept = field.accept || ''; }
    control = element;
  }
  control.name = field.key; control.required = Boolean(field.required);
  if (field.value !== undefined && field.type !== 'file' && field.type !== 'check') control.value = field.value;
  if (field.max && !(control instanceof HTMLSelectElement)) control.maxLength = field.max;
  if (field.type === 'check') { label.classList.add('official-checkbox'); label.prepend(control); }
  else label.append(control);
  return control;
}

function drawPath(shape: Shape): string {
  const line = (points: Position[]) => points.map(([x, y], index) => (index ? 'L' : 'M') + x + ',' + (-y)).join(' ');
  switch (shape.type) {
    case 'Polygon': return (shape.coordinates as Position[][]).map(ring => line(ring) + ' Z').join(' ');
    case 'MultiPolygon': return (shape.coordinates as Position[][][]).map(rings => drawPath({ type: 'Polygon', coordinates: rings })).join(' ');
    case 'LineString': return line(shape.coordinates as Position[]);
    case 'MultiLineString': return (shape.coordinates as Position[][]).map(line).join(' ');
    case 'GeometryCollection': return (shape.geometries || []).map(drawPath).join(' ');
    default: return '';
  }
}

export class OfficialWorkspace {
  private state = empty();
  private inv = '';
  private sourceId = '';
  private clueId = '';
  private placeId = '';
  private captureDetail: CaptureDetail | null = null;
  private placeDetail: PlaceDetail | null = null;
  private region = 'conus';
  private view: Bounds = bounds.conus;
  private mode: MapMode | null = null;
  private corners: Position[] = [];
  private draftToPlot: Place | undefined;
  private sourceFilter = '';
  private refreshNumber = 0;
  private captureNumber = 0;
  private placeNumber = 0;
  private pending = false;

  constructor(private request: Request, private fetchLocal: Fetch, private navigate: (view: string) => void,
              private message: (value: string) => void, private openOriginal: (capture: Capture) => void) {
    get('official-add').addEventListener('click', () => this.addMenu());
    get('official-dialog').addEventListener('cancel', event => { if (this.pending) event.preventDefault(); });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && this.mode && !document.querySelector('dialog[open]')) {
        this.mode = null; this.corners = []; this.renderPlaces();
      }
    });
  }

  private root() { return '/api/investigations/' + this.inv; }
  private base() { return this.root() + '/official'; }
  private post<T extends { id: string } = { id: string }>(path: string, data: object) {
    return this.request<T>(this.base() + '/' + path, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
    });
  }
  private error(error: unknown) { this.message(messageFor(error)); }

  async refresh(inv: string) {
    if (inv !== this.inv) {
      this.inv = inv; this.state = empty(); this.captureDetail = null; this.placeDetail = null;
      this.sourceId = ''; this.clueId = ''; this.placeId = ''; this.sourceFilter = '';
      this.region = 'conus'; this.view = bounds.conus; this.mode = null; this.corners = []; this.draftToPlot = undefined;
      this.captureNumber++; this.placeNumber++;
      const dialog = get<HTMLDialogElement>('official-dialog');
      if (dialog.open) dialog.close();
    }
    const generation = ++this.refreshNumber;
    if (inv) {
      const state = await this.request<State>(this.base());
      if (generation !== this.refreshNumber || inv !== this.inv) return;
      this.state = state;
    }
    this.render();
    if (this.placeId) await this.selectPlace(this.placeId, false);
  }

  private render() {
    this.renderOfficial(); this.renderLibrary(); this.renderClues(); this.renderPlaces();
  }

  private modal(title: string) {
    const dialog = get<HTMLDialogElement>('official-dialog');
    get('official-dialog-title').textContent = title;
    const contents = get('official-dialog-content'); contents.replaceChildren();
    if (!dialog.open) dialog.showModal();
    return { dialog, contents };
  }

  private form(title: string, fields: Field[], submit: (data: FormData) => Promise<void>, label = 'Save') {
    const { dialog, contents } = this.modal(title);
    const form = panel('form', contents, 'official-form') as HTMLFormElement;
    for (const field of fields) input(form, field);
    const error = text('p', '', form, 'official-error'); error.setAttribute('role', 'alert'); error.hidden = true;
    const actions = panel('div', form, 'actions');
    const save = text('button', label, actions) as HTMLButtonElement; save.type = 'submit';
    const cancel = btn(actions, 'Cancel', () => dialog.close());
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (this.pending) return;
      const investigation = this.inv;
      const payload = new FormData(form);
      this.pending = true; save.disabled = true; cancel.disabled = true; error.hidden = true;
      try {
        await submit(payload);
        if (investigation === this.inv) dialog.close();
      } catch (problem) {
        if (investigation === this.inv) { error.textContent = messageFor(problem); error.hidden = false; }
      } finally {
        this.pending = false; save.disabled = false; cancel.disabled = false;
      }
    });
    return form;
  }

  private options<T extends { id: string }>(rows: T[], label: (row: T) => string, prompt: string): [string, string][] {
    return [['', prompt], ...rows.map(row => [row.id, label(row)] as [string, string])];
  }
  private sourceOptions() { return this.options(this.state.sources, row => row.title, 'Choose a source'); }
  private captureFor(id: string | null) { return this.state.captures.find(row => row.id === id); }
  private factFor(id: string | null) { return this.state.facts.find(row => row.id === id); }
  private sourceFor(id: string | null) { return this.state.sources.find(row => row.id === id); }
  private ideaFor(id: string) { return this.state.ideas.find(row => row.id === id); }
  private approvedFacts(category?: string) {
    return this.state.facts.filter(row => row.published && (!category || row.category === category) && official(this.captureFor(row.capture_id)));
  }

  private addMenu() {
    const { dialog, contents } = this.modal('Add to this investigation');
    const choices = panel('div', contents, 'official-add-choices');
    btn(choices, 'Capture', () => this.editCapture(), '');
    btn(choices, 'Source', () => this.editSource());
    btn(choices, 'Fact', () => this.editFact());
    btn(choices, 'Clue', () => this.editClue());
    btn(choices, 'Idea', () => this.editIdea());
    btn(choices, 'Place', () => this.editPlace());
    btn(contents, 'Cancel', () => dialog.close());
  }

  private editSource(row?: Source, recommendedTrust = 'mine') {
    const proof = this.state.captures.filter(item => item.trust === 'official_site');
    const fields: Field[] = [
      { key: 'title', label: 'Source title', required: true, value: row?.title, max: 300 },
      { key: 'trust', label: 'Trust level', type: 'select', options: Object.entries(trust), value: row?.trust || recommendedTrust },
      { key: 'edition', label: 'Edition or release', value: row?.edition, max: 200 },
      { key: 'creator', label: 'Creator', value: row?.creator, max: 300 },
      { key: 'locator', label: 'Source locator or URL', value: row?.locator, max: 1000 },
      { key: 'acquisition_method', label: 'How you acquired it', value: row?.acquisition_method, max: 500 },
      { key: 'linked_from', label: 'Linked from this official-site capture', type: 'select',
        options: this.options(proof, item => this.captureLabel(item), 'No official link recorded'), value: row?.linked_from || '' },
      { key: 'link_note', label: 'Where the official link appears', value: row?.link_note, max: 1000 },
    ];
    this.form(row ? 'Edit source' : 'Add source', fields, async data => {
      const result = await this.post('sources' + (row ? '/' + row.id : ''), Object.fromEntries(data));
      this.sourceId = result.id; this.captureDetail = null;
      await this.refresh(this.inv); this.navigate('library'); this.message('Source saved.');
    });
  }

  private async upload(sourceId: string, file: Blob, name: string) {
    if (!file.size || file.size > 20 * 1024 * 1024) throw new Error('Original files must be between 1 byte and 20 MiB.');
    const allowed = ['text/plain', 'application/pdf', 'image/png', 'image/jpeg', 'application/octet-stream'];
    const mime = allowed.includes(file.type) ? file.type : 'application/octet-stream';
    const endpoint = this.root() + '/assets';
    const files = await this.request<{ sha256: string }[]>(endpoint);
    const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
    const hash = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
    if (files.some(item => item.sha256 === hash) &&
        !window.confirm('These bytes are already saved in this investigation. Save another original for this source?')) return '';
    const result = await this.request<{ id: string }>(endpoint, {
      method: 'POST', headers: { 'X-BME-Source': sourceId, 'X-BME-Filename': encodeURIComponent(name), 'Content-Type': mime }, body: file,
    });
    return result.id;
  }

  private editCapture(sourceId = '', dropped: File[] = []) {
    const fields: Field[] = [
      { key: 'title', label: 'Title', required: !sourceId, max: 300, value: this.sourceFor(sourceId)?.title ?? dropped[0]?.name },
      { key: 'source_id', label: 'Save to an existing source', type: 'select', value: sourceId,
        options: this.options(this.state.sources, row => row.title, 'Create a source from the title') },
      { key: 'trust', label: 'Trust level for a new source', type: 'select', options: Object.entries(trust), value: 'mine' },
      { key: 'source_date', label: 'Source date', type: 'date' },
      { key: 'series', label: 'Capture series (same value for re-imports)', max: 300 },
      { key: 'text', label: 'Paste capture text', type: 'textarea', max: 64000 },
      { key: 'files', label: 'Local originals', type: 'file', multiple: true },
    ];
    const form = this.form('Save a capture', fields, async data => {
      let source = str(data, 'source_id');
      if (!source) {
        source = (await this.post('sources', { title: str(data, 'title'), trust: str(data, 'trust') })).id;
        (form.elements.namedItem('source_id') as HTMLSelectElement).add(new Option(str(data, 'title'), source, true, true));
      }
      const pasted = str(data, 'text');
      const items = [...dropped, ...data.getAll('files').filter((value): value is File => value instanceof File && Boolean(value.name))];
      const attach = async (file: Blob, name: string, series: string) => {
        const assetId = await this.upload(source, file, name);
        if (!assetId) return;
        return (await this.post('captures', { asset_id: assetId, source_date: str(data, 'source_date'), series })).id;
      };
      let last = pasted ? await attach(new Blob([pasted], { type: 'text/plain' }), 'pasted-text.txt',
        str(data, 'series') || 'Pasted text') : '';
      for (const file of items) {
        const series = items.length === 1 && !pasted ? str(data, 'series') : '';
        last = await attach(file, file.name, series) || last;
      }
      this.sourceId = source; this.captureDetail = null;
      await this.refresh(this.inv); this.navigate('library');
      if (last) await this.selectCapture(last);
      this.message(last ? 'Capture saved with its verified original.' : 'Source saved.');
    });
    const sourceChoice = form.elements.namedItem('source_id') as HTMLSelectElement;
    const title = form.elements.namedItem('title') as HTMLInputElement;
    sourceChoice.addEventListener('change', () => {
      title.required = !sourceChoice.value;
      if (!title.value) title.value = this.sourceFor(sourceChoice.value)?.title || '';
    });
    if (dropped.length) text('small', dropped.map(file => file.name).join(', '), form);
  }

  private editFact(row?: Fact, context: Context = {}) {
    const fields: Field[] = [
      { key: 'title', label: 'Fact title', required: true, value: row?.title || context.excerpt?.slice(0, 120), max: 300 },
      { key: 'statement', label: 'Attributed statement or paraphrase', type: 'textarea', value: row?.statement || context.excerpt, max: 4000 },
      { key: 'excerpt', label: 'Exact excerpt', type: 'textarea', value: row?.excerpt ?? context.excerpt, max: 4000 },
      { key: 'capture_id', label: 'Capture', type: 'select', value: row?.capture_id || context.capture?.id || '',
        options: this.options(this.state.captures, item => this.captureLabel(item), 'Choose a capture') },
      { key: 'source_id', label: 'Source for a fact without a capture', type: 'select', value: row?.source_id || '', options: this.sourceOptions() },
      { key: 'locator', label: 'Page, timestamp, or passage locator', value: row?.locator || context.locator, max: 1000 },
      { key: 'source_date', label: 'Source date', type: 'date', value: row?.source_date || context.capture?.source_date },
      { key: 'category', label: 'Fact type', type: 'select', options: Object.entries(categories), value: row?.category },
      { key: 'publish', label: 'Publish this sourced fact for linking', type: 'check', value: context.excerpt && context.locator ? 'yes' : '' },
    ];
    this.form(row ? 'Complete fact draft' : 'Add fact', fields, async data => {
      await this.post('facts' + (row ? '/' + row.id : ''), { ...Object.fromEntries(data), publish: data.has('publish') });
      await this.refresh(this.inv); this.message(data.has('publish') ? 'Sourced fact saved.' : 'Fact draft saved in the Library.');
    });
  }

  private editClue(row?: Clue) {
    this.form(row ? 'Edit clue' : 'Add clue', [
      { key: 'title', label: 'Clue title', required: true, max: 300, value: row?.title },
      { key: 'prompt', label: 'Clue text or context', type: 'textarea', max: 4000, value: row?.prompt },
      { key: 'solved_fact_id', label: 'Official reported-solved citation', type: 'select', value: row?.solved_fact_id || '',
        options: this.options(this.approvedFacts('solved'), fact => fact.title, 'No solved report') },
    ], async data => {
      this.clueId = (await this.post('clues' + (row ? '/' + row.id : ''), Object.fromEntries(data))).id;
      await this.refresh(this.inv); this.navigate('clues'); this.message('Clue saved.');
    });
  }

  private editIdea(row?: Idea, context: Context = {}) {
    this.form(row ? 'Edit idea' : 'Add idea', [
      { key: 'title', label: 'Your reading', required: true, max: 2000, value: row?.statement || context.excerpt },
      { key: 'clue_id', label: 'Clue', type: 'select', value: row?.clue_id || this.clueId,
        options: this.options(this.state.clues, item => item.title, 'Ungrouped idea') },
      { key: 'test_criteria', label: 'What would rule it out?', type: 'textarea', max: 2000, value: row?.test_criteria },
      { key: 'capture_id', label: 'Capture', type: 'select', value: row?.capture_id || context.capture?.id || '',
        options: this.options(this.state.captures, item => this.captureLabel(item), 'Choose a capture') },
      { key: 'excerpt', label: 'Relevant passage', type: 'textarea', value: row?.excerpt || context.excerpt, max: 4000 },
      { key: 'checkpoint_fact_id', label: 'Official checkpoint citation', type: 'select', value: row?.checkpoint_fact_id || '',
        options: this.options(this.approvedFacts('checkpoint'), fact => fact.title, 'No checkpoint claim') },
      { key: 'checkpoint_reason', label: 'Why this reading reaches the checkpoint', type: 'textarea', value: row?.checkpoint_reason || '', max: 2000 },
    ], async data => {
      await this.post('ideas' + (row ? '/' + row.id : ''), Object.fromEntries(data));
      this.clueId = str(data, 'clue_id');
      await this.refresh(this.inv); this.navigate('clues'); this.message('Idea saved.');
    });
  }

  private linkFact(idea: Idea) {
    this.form('Link a fact to this idea', [
      { key: 'fact_id', label: 'Published fact', type: 'select', required: true,
        options: this.options(this.state.facts.filter(row => row.published), row => row.title, 'Choose a fact') },
      { key: 'relation', label: 'Relationship', type: 'select', options: [['supports', 'Supports'], ['challenges', 'Challenges']] },
    ], async data => {
      await this.post('ideas/' + idea.id + '/facts', Object.fromEntries(data));
      await this.refresh(this.inv); this.message('Fact linked.');
    });
  }

  private captureLabel(capture: Capture) {
    return [this.sourceFor(capture.source_id)?.title, capture.edition, capture.series, stamp(capture.created_at)].filter(Boolean).join(' · ');
  }

  private citation(fact: Fact, parent: HTMLElement) {
    const capture = this.captureFor(fact.capture_id);
    const source = this.sourceFor(fact.source_id);
    text('small', [source?.title, capture?.edition || source?.edition, fact.locator, fact.source_date,
      capture ? trust[capture.trust] : source ? trust[source.trust] : '', capture?.linked_from ? 'Linked by official site' : ''].filter(Boolean).join(' · '), parent);
    if (capture) btn(parent, 'Open cited capture', () => {
      this.navigate('library'); void this.selectCapture(capture.id).catch(error => this.error(error));
    }, 'official-text-button');
  }

  private renderFact(fact: Fact, parent: HTMLElement) {
    const item = panel('article', parent, 'official-record');
    text('h3', fact.title, item);
    if (!fact.published) btn(item, 'Complete draft', () => this.editFact(fact));
    if (fact.category !== 'statement') text('span', categories[fact.category], item, 'official-chip');
    if (fact.statement && fact.statement !== fact.title) text('p', fact.statement, item);
    if (fact.excerpt && fact.statement !== fact.excerpt) text('blockquote', fact.excerpt, item);
    if (fact.source_id) this.citation(fact, item);
    return item;
  }

  private renderOfficial() {
    const target = get('official-home'); target.replaceChildren();
    const title = panel('div', target, 'official-page-heading');
    text('h2', 'Official', title);
    text('p', 'Review attributed statements and see which places changed when a rule was approved.', title);
    const grid = panel('div', target, 'official-home-grid');
    const factsPanel = panel('section', grid, 'official-panel');
    text('h3', 'Official statements', factsPanel);
    const facts = this.approvedFacts();
    if (!facts.length) {
      text('p', 'Save an official-site capture, then publish a fact from a passage.', factsPanel);
      btn(factsPanel, 'Add official source', () => this.editSource(undefined, 'official_site'));
    }
    for (const fact of facts) this.renderFact(fact, factsPanel);
    const updates = panel('section', grid, 'official-panel');
    text('h3', 'What’s new', updates);
    const captures = this.state.captures.filter(official);
    if (!captures.length) text('p', 'Re-import a capture to compare it with the previous capture of the same edition and series.', updates);
    for (const capture of captures.slice(0, 12)) {
      const item = panel('div', updates, 'official-list-row');
      btn(item, this.captureLabel(capture), () => {
        this.navigate('library'); void this.selectCapture(capture.id).catch(error => this.error(error));
      }, 'official-text-button');
    }
    const rules = panel('section', target, 'official-panel official-rules');
    const bar = panel('div', rules, 'official-section-heading');
    text('h3', 'Place rules', bar);
    if (facts.length) btn(bar, 'Draft rule', () => this.editRule());
    if (!this.state.rules.length) text('p', 'Cite an official fact before drafting a rule for a region.', rules);
    for (const rule of this.state.rules) {
      const item = panel('article', rules, 'official-record');
      text('h3', rule.title, item);
      const active = this.state.active_rule_ids.includes(rule.id);
      text('small', [kinds[rule.kind], regions[rule.region], active ? 'Current' : rule.reviewed_at ? 'Earlier approval' : 'Draft'].join(' · '), item);
      const fact = this.factFor(rule.fact_id);
      if (fact) { text('p', fact.statement, item); this.citation(fact, item); }
      if (!rule.reviewed_at) btn(item, 'Review and approve', () => this.approveRule(rule));
      else {
        text('small', 'Reviewed ' + stamp(rule.reviewed_at) + ' · ' + rule.review_note, item);
        const changes = JSON.parse(rule.changes_json || '[]') as Change[];
        if (changes.length) {
          const list = panel('ul', item, 'official-changes');
          for (const change of changes) {
            const li = text('li', checks[change.check] + ' · ' + statusName(change.before) + ' → ' + statusName(change.after), list);
            btn(li, change.title, () => { this.navigate('places'); void this.selectPlace(change.place_id).catch(error => this.error(error)); },
              'official-text-button');
          }
        } else text('small', 'No place status changed at approval.', item);
      }
    }
  }

  private editRule() {
    this.form('Draft an official place rule', [
      { key: 'title', label: 'Rule title', required: true, max: 300 },
      { key: 'fact_id', label: 'Official fact', type: 'select', required: true,
        options: this.options(this.approvedFacts(), item => item.title, 'Choose a citation') },
      { key: 'kind', label: 'Check', type: 'select', options: Object.entries(kinds) },
      { key: 'region', label: 'Region', type: 'select', options: Object.entries(regions) },
      { key: 'geometry', label: 'Reviewed GeoJSON geometry for map, exclusion, or distance', type: 'textarea', max: 60000 },
    ], async data => {
      const raw = str(data, 'geometry').trim();
      await this.post('rules', { ...Object.fromEntries(data), geometry: raw ? JSON.parse(raw) : null });
      await this.refresh(this.inv); this.message('Rule draft saved for review.');
    });
  }

  private approveRule(rule: Rule) {
    this.form('Approve ' + rule.title, [
      { key: 'note', label: 'What did you verify in the citation and geometry?', type: 'textarea', required: true, max: 2000 },
    ], async data => {
      const result = await this.post<{ id: string; changes: Change[] }>('rules/' + rule.id + '/activate', Object.fromEntries(data));
      await this.refresh(this.inv);
      this.message('Rule approved. ' + result.changes.length + ' place status change(s).');
    }, 'Approve and re-check places');
  }

  private renderLibrary() {
    const target = get('official-library'); target.replaceChildren();
    const heading = panel('div', target, 'official-page-heading');
    text('h2', 'Library', heading);
    text('p', 'Save originals, review captures, and turn a passage into an attributed fact.', heading);
    const layout = panel('div', target, 'official-split');
    const sources = panel('section', layout, 'official-panel');
    text('h3', 'Sources', sources);
    const drop = btn(sources, 'Drop files or add a capture', () => this.editCapture(this.sourceId), 'official-drop');
    for (const event of ['dragenter', 'dragover']) drop.addEventListener(event, e => { e.preventDefault(); drop.classList.add('dragging'); });
    drop.addEventListener('dragleave', () => { drop.classList.remove('dragging'); });
    drop.addEventListener('drop', event => {
      event.preventDefault(); drop.classList.remove('dragging');
      const files = Array.from(event.dataTransfer?.files || []);
      if (files.length) this.editCapture(this.sourceId, files);
    });
    const filter = input(sources, { key: 'trust_filter', label: 'Filter by trust', type: 'select',
      value: this.sourceFilter, options: [['', 'All trust levels'], ...Object.entries(trust)] });
    filter.addEventListener('change', () => { this.sourceFilter = filter.value; this.renderLibrary(); });
    for (const row of this.state.sources.filter(item => !this.sourceFilter || item.trust === this.sourceFilter)) {
      const option = btn(sources, row.title, () => {
        this.sourceId = row.id; this.captureDetail = null; this.captureNumber++; this.renderLibrary();
      }, 'official-list-button');
      option.setAttribute('aria-pressed', String(row.id === this.sourceId));
      text('small', [trust[row.trust], row.edition].filter(Boolean).join(' · '), sources, 'official-list-meta');
    }
    const detail = panel('section', layout, 'official-panel');
    const source = this.sourceFor(this.sourceId);
    if (source) {
      const bar = panel('div', detail, 'official-section-heading');
      text('h3', source.title, bar);
      btn(bar, 'Edit source', () => this.editSource(source));
      if (source.locator) text('p', source.locator, detail, 'official-wrap');
      text('small', [trust[source.trust], source.edition, source.creator, source.acquisition_method].filter(Boolean).join(' · '), detail);
      const versions = this.state.captures.filter(row => row.source_id === source.id);
      text('h3', 'Captures', detail);
      if (!versions.length) text('p', 'Add a capture to keep a dated copy of this source.', detail);
      for (const row of versions) {
        btn(detail, row.original_filename + ' · ' + stamp(row.created_at), () => {
          void this.selectCapture(row.id).catch(error => this.error(error));
        }, 'official-list-button');
      }
      for (const original of this.state.uncatalogued_originals.filter(row => row.source_id === source.id)) {
        btn(detail, 'Catalog saved original · ' + original.original_filename, () => this.catalogOriginal(original.id));
      }
      if (this.captureDetail?.capture.source_id === source.id) this.renderCapture(detail, this.captureDetail);
    } else text('p', 'Choose a source to see its captures and dates.', detail);

    const facts = panel('section', target, 'official-panel official-library-facts');
    text('h3', 'Facts and drafts', facts);
    const relevant = this.state.facts.filter(row => !this.sourceId || row.source_id === this.sourceId || !row.published);
    if (!relevant.length) text('p', 'Select a passage in a capture or use + Add to record a fact.', facts);
    for (const row of relevant) this.renderFact(row, facts);
  }

  private catalogOriginal(assetId: string) {
    this.form('Catalog a saved original', [
      { key: 'source_date', label: 'Source date', type: 'date' },
      { key: 'series', label: 'Capture series', max: 300 },
    ], async data => {
      const result = await this.post('captures', { ...Object.fromEntries(data), asset_id: assetId });
      await this.refresh(this.inv); await this.selectCapture(result.id);
      this.message('Existing original cataloged as a capture.');
    });
  }

  private async selectCapture(id: string) {
    const capture = this.captureFor(id);
    if (!capture) return;
    this.sourceId = capture.source_id;
    const generation = ++this.captureNumber;
    try {
      const detail = await this.request<CaptureDetail>(this.base() + '/captures/' + id);
      if (generation !== this.captureNumber) return;
      this.captureDetail = detail;
    } catch (error) {
      if (generation !== this.captureNumber) return;
      this.captureDetail = { capture, text: null, previous_id: null, diff: [] };
      this.error(error);
    }
    this.renderLibrary();
  }

  private renderCapture(parent: HTMLElement, detail: CaptureDetail) {
    const capture = this.captureFor(detail.capture.id);
    if (!capture) return;
    const section = panel('section', parent, 'official-capture');
    text('h3', capture.original_filename, section);
    text('small', [trust[capture.trust], capture.edition, capture.source_date, 'Captured ' + stamp(capture.created_at)].filter(Boolean).join(' · '), section);
    if (capture.linked_from) {
      text('small', 'Official link · ' + capture.link_note, section);
      btn(section, 'Open linking capture', () => { void this.selectCapture(capture.linked_from!).catch(error => this.error(error)); }, 'official-text-button');
    }
    btn(section, 'Open verified original', () => this.openOriginal(capture));
    let selection: HTMLTextAreaElement | null = null;
    if (detail.text !== null) {
      selection = input(section, { key: 'capture_text', label: 'Select a passage', type: 'textarea', value: detail.text }) as HTMLTextAreaElement;
      selection.readOnly = true; selection.rows = 7;
    } else text('p', 'Open the original and enter the passage and locator manually.', section);
    const context = () => {
      const start = selection?.selectionStart ?? 0;
      const excerpt = selection?.value.slice(start, selection.selectionEnd).slice(0, 4000) || '';
      return { capture, excerpt, locator: excerpt ? 'Line ' + (selection!.value.slice(0, start).split('\n').length) : '' };
    };
    const actions = panel('div', section, 'actions');
    btn(actions, 'Fact', () => this.editFact(undefined, context()));
    btn(actions, 'Idea', () => this.editIdea(undefined, context()));
    btn(actions, 'Place', () => this.editPlace(undefined, context()));
    if (detail.previous_id) {
      text('h3', 'Changes from previous capture', section);
      if (!detail.diff.length) text('p', 'No text changes available for this pair.', section);
      for (const change of detail.diff) text('p', (change.kind === 'added' ? 'Added · ' : 'Removed · ') + change.text, section, 'official-diff ' + change.kind);
    }
  }

  private renderClues() {
    const target = get('official-clues'); target.replaceChildren();
    const title = panel('div', target, 'official-page-heading');
    text('h2', 'Clues', title);
    text('p', 'Compare your readings against the sources and record what would rule each one out.', title);
    const layout = panel('div', target, 'official-split');
    const list = panel('section', layout, 'official-panel');
    text('h3', 'Clues', list);
    btn(list, 'Add clue', () => this.editClue());
    const options = [['', 'Ungrouped ideas'], ...this.state.clues.map(row => [row.id, row.title])];
    for (const [id, label] of options) {
      const choice = btn(list, label, () => { this.clueId = id; this.renderClues(); }, 'official-list-button');
      choice.setAttribute('aria-pressed', String(id === this.clueId));
    }
    const detail = panel('section', layout, 'official-panel');
    const clue = this.state.clues.find(row => row.id === this.clueId);
    const bar = panel('div', detail, 'official-section-heading');
    text('h3', clue?.title || 'Ungrouped ideas', bar);
    if (clue) btn(bar, 'Edit clue', () => this.editClue(clue));
    if (clue?.prompt) text('p', clue.prompt, detail);
    if (clue?.solved_fact_id) {
      const fact = this.factFor(clue.solved_fact_id);
      if (fact) {
        text('span', 'Reported solved', detail, 'official-chip');
        text('p', fact.statement, detail);
        this.citation(fact, detail);
      }
    }
    btn(detail, 'Add idea', () => this.editIdea());
    const readings = panel('div', detail, 'official-ideas');
    const ideas = this.state.ideas.filter(row => (row.clue_id || '') === this.clueId);
    if (!ideas.length) text('p', 'Add a reading to start a comparison.', readings);
    for (const idea of ideas) {
      const card = panel('article', readings, 'official-idea-card');
      text('h3', idea.statement, card);
      text('small', 'What would rule it out?', card);
      text('p', idea.test_criteria || 'Add a way to test this reading.', card);
      if (idea.excerpt) text('blockquote', idea.excerpt, card);
      const capture = this.captureFor(idea.capture_id);
      if (capture) btn(card, this.captureLabel(capture), () => {
        this.navigate('library'); void this.selectCapture(capture.id).catch(error => this.error(error));
      }, 'official-text-button');
      if (idea.checkpoint_fact_id) {
        const fact = this.factFor(idea.checkpoint_fact_id);
        if (fact) {
          text('h4', 'Checkpoint claim', card);
          text('p', idea.checkpoint_reason || '', card);
          this.citation(fact, card);
        }
      }
      for (const [relation, label] of [['supports', 'Supports'], ['challenges', 'Challenges']]) {
        text('h4', label, card);
        const links = this.state.fact_links.filter(link => link.idea_id === idea.id && link.relation === relation);
        if (!links.length) text('small', 'None linked.', card);
        for (const link of links) {
          const fact = this.factFor(link.fact_id);
          if (fact) { text('p', fact.statement, card); this.citation(fact, card); }
        }
      }
      for (const link of this.state.place_ideas.filter(item => item.idea_id === idea.id)) {
        const place = this.state.places.find(item => item.id === link.place_id);
        if (place) btn(card, 'Map · ' + place.title, () => {
          this.navigate('places'); void this.selectPlace(place.id).catch(error => this.error(error));
        }, 'official-text-button');
      }
      const actions = panel('div', card, 'actions');
      btn(actions, 'Link fact', () => this.linkFact(idea));
      btn(actions, 'Edit idea', () => this.editIdea(idea));
    }
  }

  private editPlace(row?: Place, context: Context = {}, drawing?: Shape) {
    const shape = drawing ? JSON.stringify(drawing) : row?.geometry_json ?? '';
    this.form(row ? 'Edit place' : 'Add place', [
      { key: 'title', label: 'Place title', required: true, value: row?.title || context.excerpt?.slice(0, 120), max: 300 },
      { key: 'region', label: 'Region', type: 'select', options: Object.entries(regions), value: drawing ? this.region : row?.region || this.region },
      { key: 'geometry', label: 'Pin or area geometry (GeoJSON)', type: 'textarea', value: shape, max: 60000 },
      { key: 'capture_id', label: 'Capture', type: 'select', value: row?.capture_id || context.capture?.id || '',
        options: this.options(this.state.captures, item => this.captureLabel(item), 'Choose a capture') },
      { key: 'excerpt', label: 'Relevant passage', type: 'textarea', value: row?.excerpt || context.excerpt, max: 4000 },
    ], async data => {
      const raw = str(data, 'geometry').trim();
      const result = await this.post('places' + (row ? '/' + row.id : ''), {
        ...Object.fromEntries(data), geometry: raw ? JSON.parse(raw) : null,
      });
      await this.refresh(this.inv); this.navigate('places'); await this.selectPlace(result.id);
      this.message('Place saved and checked.');
    });
  }

  private async selectPlace(id: string, fit = true) {
    const row = this.state.places.find(place => place.id === id);
    if (!row) return;
    const generation = ++this.placeNumber;
    if (id !== this.placeId) this.placeDetail = null;
    this.placeId = id;
    if (fit || this.region !== row.region) {
      this.region = row.region; this.view = bounds[row.region];
      if (row.geometry_json) this.fitShape(JSON.parse(row.geometry_json) as Shape);
    }
    this.renderPlaces();
    const detail = await this.request<PlaceDetail>(this.base() + '/places/' + id);
    if (generation !== this.placeNumber) return;
    this.placeDetail = detail; this.renderPlaces();
  }

  private fitShape(shape: Shape) {
    const gather = (node: unknown): Position[] => Array.isArray(node)
      ? typeof node[0] === 'number' ? [node as Position] : node.flatMap(gather)
      : [];
    const points = gather(shape.coordinates);
    if (!points.length) return;
    const x = points.map(point => point[0]), y = points.map(point => point[1]);
    const west = Math.min(...x), east = Math.max(...x), south = Math.min(...y), north = Math.max(...y);
    const pad = Math.max(east - west, north - south, .045) * .6;
    this.view = [west - pad, south - pad, east + pad, north + pad];
  }

  private zoom(factor: number) {
    const [west, south, east, north] = this.view;
    const cx = (west + east) / 2, cy = (south + north) / 2;
    const width = (east - west) * factor, height = (north - south) * factor;
    if (Math.max(width, height) > 100 || Math.min(width, height) < .0005) return;
    this.view = [cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2];
    this.renderPlaces();
  }

  private mapGeometry(svg: SVGSVGElement, geometry: Shape, css: string, onclick?: () => void) {
    let node: SVGElement;
    if (geometry.type === 'Point') {
      const point = document.createElementNS(svgNS, 'circle');
      const [lon, lat] = geometry.coordinates as Position;
      point.setAttribute('cx', String(lon)); point.setAttribute('cy', String(-lat));
      point.setAttribute('r', String(Math.max(this.view[2] - this.view[0], this.view[3] - this.view[1]) / 110));
      node = point;
    } else {
      const path = document.createElementNS(svgNS, 'path');
      path.setAttribute('d', drawPath(geometry)); path.setAttribute('fill-rule', 'evenodd');
      node = path;
    }
    node.setAttribute('class', css); node.setAttribute('vector-effect', 'non-scaling-stroke');
    if (onclick) node.addEventListener('click', event => {
      if (this.mode) return;
      event.stopPropagation(); onclick();
    });
    svg.append(node);
  }

  private renderPlaces() {
    const target = get('official-places'); target.replaceChildren();
    const heading = panel('div', target, 'official-page-heading');
    text('h2', 'Map', heading);
    text('p', 'Draw a place, link it to a reading, and review each check before planning a visit.', heading);
    const layout = panel('div', target, 'official-map-layout');
    const mapPanel = panel('section', layout, 'official-panel');
    text('h3', 'Places', mapPanel);
    const toolbar = panel('div', mapPanel, 'official-map-toolbar');
    const region = input(toolbar, { key: 'region', label: 'Region', type: 'select', options: Object.entries(regions), value: this.region });
    region.addEventListener('change', () => {
      this.region = region.value; this.view = bounds[this.region]; this.mode = null; this.corners = [];
      this.placeId = ''; this.placeDetail = null; this.placeNumber++;
      this.renderPlaces();
    });
    const tools = panel('div', toolbar, 'actions');
    const modeButton = (mode: MapMode, label: string) => {
      const button = btn(tools, label, () => {
        const selected = this.placeDetail?.place;
        this.draftToPlot = selected && !selected.geometry_json ? selected : undefined;
        this.mode = mode; this.corners = []; this.renderPlaces();
      });
      button.setAttribute('aria-pressed', String(this.mode === mode));
    };
    modeButton('pin', 'Drop pin'); modeButton('area', 'Draw area');
    btn(tools, 'Zoom in', () => this.zoom(.5));
    btn(tools, 'Zoom out', () => this.zoom(2));
    btn(tools, 'Fit region', () => { this.view = bounds[this.region]; this.renderPlaces(); });
    if (this.mode === 'area') {
      btn(tools, 'Undo corner', () => { this.corners.pop(); this.renderPlaces(); });
      const save = btn(tools, 'Use area', () => {
        if (this.corners.length < 3) return;
        const coordinates = [[...this.corners, this.corners[0]]];
        this.mode = null; this.corners = []; this.renderPlaces();
        this.editPlace(this.draftToPlot, {}, { type: 'Polygon', coordinates });
      }, '');
      save.disabled = this.corners.length < 3;
    }
    if (this.mode) btn(tools, 'Cancel drawing', () => { this.mode = null; this.corners = []; this.renderPlaces(); });
    const svg = document.createElementNS(svgNS, 'svg'); svg.id = 'places-map';
    svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', 'Local places and approved search geometry');
    svg.setAttribute('tabindex', '0');
    svg.classList.toggle('drawing', Boolean(this.mode));
    const [west, south, east, north] = this.view;
    svg.setAttribute('viewBox', [west, -north, east - west, north - south].join(' '));
    const [rw, rs, re, rn] = bounds[this.region];
    this.mapGeometry(svg, { type: 'Polygon', coordinates: [[[rw, rs], [re, rs], [re, rn], [rw, rn], [rw, rs]]] }, 'official-map-frame');
    const active = this.state.rules.filter(row => row.region === this.region && this.state.active_rule_ids.includes(row.id) && row.geometry_json);
    for (const rule of active) this.mapGeometry(svg, JSON.parse(rule.geometry_json!), 'official-layer ' + rule.kind);
    const visible = this.state.places.filter(row => row.region === this.region);
    for (const row of visible) if (row.geometry_json) {
      this.mapGeometry(svg, JSON.parse(row.geometry_json), 'official-place-shape' + (row.id === this.placeId ? ' selected' : ''),
        () => { void this.selectPlace(row.id).catch(error => this.error(error)); });
    }
    const eligibility = this.placeDetail?.checks.search.eligible_geometry;
    if (eligibility) this.mapGeometry(svg, eligibility, 'official-layer overlap');
    for (const visit of this.placeDetail?.visits || []) if (visit.track_json) {
      this.mapGeometry(svg, JSON.parse(visit.track_json), 'official-visit-track');
    }
    if (this.corners.length) {
      this.mapGeometry(svg, { type: 'LineString', coordinates: this.corners }, 'official-visit-track');
      for (const point of this.corners) this.mapGeometry(svg, { type: 'Point', coordinates: point }, 'official-place-shape');
    }
    this.enableMapNavigation(svg);
    svg.addEventListener('click', event => {
      if (!this.mode) return;
      const matrix = svg.getScreenCTM();
      if (!matrix) return;
      const screen = svg.createSVGPoint(); screen.x = event.clientX; screen.y = event.clientY;
      const position = screen.matrixTransform(matrix.inverse());
      const point: Position = [Number(position.x.toFixed(7)), Number((-position.y).toFixed(7))];
      if (point[0] < rw || point[0] > re || point[1] < rs || point[1] > rn) {
        this.message('Choose a point inside the regional outline.'); return;
      }
      if (this.mode === 'pin') {
        this.mode = null; this.renderPlaces(); this.editPlace(this.draftToPlot, {}, { type: 'Point', coordinates: point });
      } else if (this.corners.length < 1000) { this.corners.push(point); this.renderPlaces(); }
    });
    mapPanel.append(svg);
    const instruction = this.mode === 'pin' ? 'Click the map to drop a pin.'
      : this.mode === 'area' ? String(this.corners.length) + ' corners · Select Use area to finish.'
      : active.length ? 'Green · approved search map. Orange · exclusions. Amber · eligible overlap.'
      : 'Regional coordinate outline. Add approved search geometry to see the search map.';
    const mapNote = text('small', instruction, mapPanel); mapNote.setAttribute('role', 'status');
    for (const row of visible) {
      const button = btn(mapPanel, row.title + (row.geometry_json ? '' : ' · Draft'), () => {
        void this.selectPlace(row.id).catch(error => this.error(error));
      }, 'official-list-button');
      button.setAttribute('aria-pressed', String(row.id === this.placeId));
    }
    const inspector = panel('section', layout, 'official-panel official-place-inspector');
    if (this.placeDetail) this.renderPlaceDetail(inspector, this.placeDetail);
    else text('p', this.placeId ? 'Checking this place…' : 'Select a place to see its checks and visits.', inspector);
    const exports = panel('section', target, 'official-panel official-library-facts');
    text('h3', 'Export', exports);
    const actions = panel('div', exports, 'actions');
    btn(actions, 'Investigation folder (ZIP)', () => { void this.download('zip').catch(error => this.error(error)); });
    btn(actions, 'Facts CSV', () => { void this.download('csv').catch(error => this.error(error)); });
    btn(actions, this.placeId ? 'Selected place KML' : 'All places KML', () => { void this.download('kml', this.placeId).catch(error => this.error(error)); });
  }

  private enableMapNavigation(svg: SVGSVGElement) {
    const translate = (view: Bounds, x: number, y: number): Bounds => [view[0] + x, view[1] + y, view[2] + x, view[3] + y];
    let drag: { x: number; y: number; view: Bounds; scale: number } | null = null;
    let moved = false;
    svg.addEventListener('pointerdown', event => {
      if (this.mode || event.button !== 0) return;
      const scale = svg.getScreenCTM()?.a;
      if (!scale) return;
      moved = false; drag = { x: event.clientX, y: event.clientY, view: this.view, scale };
    });
    svg.addEventListener('pointermove', event => {
      if (!drag) return;
      const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
      if (!moved && Math.hypot(dx, dy) < 4) return;
      if (!moved) { moved = true; svg.setPointerCapture(event.pointerId); }
      this.view = translate(drag.view, -dx / drag.scale, dy / drag.scale);
      const [west, south, east, north] = this.view;
      svg.setAttribute('viewBox', [west, -north, east - west, north - south].join(' '));
    });
    const end = () => {
      drag = null;
      if (moved) { moved = false; this.renderPlaces(); get('places-map').focus(); }
    };
    svg.addEventListener('pointerup', end); svg.addEventListener('pointercancel', end);
    svg.addEventListener('pointerleave', () => { if (!moved) drag = null; });
    svg.addEventListener('keydown', event => {
      const [west, south, east, north] = this.view;
      const stepX = (east - west) / 8, stepY = (north - south) / 8;
      const steps: Record<string, Position> = {
        ArrowLeft: [-stepX, 0], ArrowRight: [stepX, 0], ArrowUp: [0, stepY], ArrowDown: [0, -stepY],
      };
      if (steps[event.key]) {
        this.view = translate(this.view, ...steps[event.key]); this.renderPlaces();
      } else if (event.key === '+' || event.key === '-') this.zoom(event.key === '+' ? .5 : 2);
      else return;
      event.preventDefault(); get('places-map').focus();
    });
  }

  private renderPlaceDetail(panelEl: HTMLElement, detail: PlaceDetail) {
    const { place } = detail;
    text('h3', place.title, panelEl);
    const actions = panel('div', panelEl, 'actions');
    btn(actions, 'Edit place', () => this.editPlace(place));
    btn(actions, 'Link idea', () => this.linkPlace(place));
    if (!place.geometry_json) text('small', 'Use Drop pin or Draw area to plot this draft.', panelEl);
    if (place.excerpt) text('blockquote', place.excerpt, panelEl);
    const capture = this.captureFor(place.capture_id);
    if (capture) btn(panelEl, 'Open place citation', () => {
      this.navigate('library'); void this.selectCapture(capture.id).catch(error => this.error(error));
    }, 'official-text-button');
    for (const link of this.state.place_ideas.filter(item => item.place_id === place.id)) {
      const idea = this.ideaFor(link.idea_id);
      if (idea) btn(panelEl, 'Idea · ' + idea.statement, () => {
        this.clueId = idea.clue_id || ''; this.renderClues(); this.navigate('clues');
      }, 'official-text-button');
    }
    const cards = panel('div', panelEl, 'official-checks');
    for (const keys of [['search'], ['ownership', 'access'], ['structure'], ['route'], ['distance']]) {
      const card = panel('div', cards, 'official-check-card');
      for (const key of keys) {
        const entry = detail.checks[key];
        const row = panel('div', card, 'official-check-row');
        text('strong', checks[key], row);
        text('span', statusName(entry.status), row, 'official-chip ' + entry.status);
        text('p', entry.reason, card);
        if (entry.checked_on || entry.source_title) text('small', ['Sourced assessment', entry.source_title, entry.checked_on].filter(Boolean).join(' · '), card);
        else {
          const version = this.state.rules.find(rule => rule.id === entry.rule_id);
          if (version?.reviewed_at) text('small', 'Rechecked now · rule approved ' + stamp(version.reviewed_at), card);
        }
        for (const id of new Set([entry.fact_id, entry.exclusion_fact_id])) {
          const fact = id && this.factFor(id);
          if (fact) this.citation(fact, card);
        }
        if (key !== 'search' && place.geometry_json && !(key === 'distance' &&
          this.state.rules.some(rule => rule.id === entry.rule_id && rule.geometry_json))) {
          btn(card, 'Assess ' + checks[key].toLowerCase(), () => this.assess(place, key), 'official-text-button');
        }
      }
    }
    const visitHeading = panel('div', panelEl, 'official-section-heading');
    text('h3', 'Visits', visitHeading);
    btn(visitHeading, 'Trip checklist and visit log', () => this.recordVisit(detail));
    if (!detail.visits.length) text('small', 'No visits logged.', panelEl);
    for (const visit of detail.visits) {
      const row = panel('article', panelEl, 'official-record');
      text('h3', visit.visited_on + ' · ' + outcomes[visit.outcome], row);
      text('p', 'Route · ' + visit.route, row); text('p', 'Coverage · ' + visit.coverage, row);
      if (visit.conditions) text('small', visit.conditions, row);
      const checklist = JSON.parse(visit.checklist_json) as Record<string, { reviewed_for_visit: boolean; status: string }>;
      const reviewed = Object.keys(checklist).filter(key => checklist[key].reviewed_for_visit);
      if (reviewed.length) text('small', 'Reviewed · ' + reviewed.map(key => checks[key] + ' (' + statusName(checklist[key].status) + ')').join(', '), row);
    }
  }

  private linkPlace(place: Place) {
    this.form('Link a place to an idea', [
      { key: 'idea_id', label: 'Idea', type: 'select', required: true,
        options: this.options(this.state.ideas, idea => idea.statement, 'Choose an idea') },
    ], async data => {
      await this.post('places/' + place.id + '/ideas', Object.fromEntries(data));
      await this.refresh(this.inv); this.message('Place linked.');
    });
  }

  private assess(place: Place, kind: string) {
    this.form('Assess ' + checks[kind].toLowerCase(), [
      { key: 'status', label: 'Result', type: 'select', options: [['unknown', 'Unknown'], ['pass', 'Pass'], ['fail', 'Fail']] },
      { key: 'source_id', label: 'Source', type: 'select', required: true, options: this.sourceOptions() },
      { key: 'checked_on', label: 'Date checked', type: 'date', required: true },
      { key: 'note', label: 'What did the source confirm? Include route details where relevant.', type: 'textarea', required: true, max: 2000 },
    ], async data => {
      await this.post('places/' + place.id + '/assessments', { ...Object.fromEntries(data), kind });
      await this.selectPlace(place.id, false); this.message('Assessment recorded.');
    });
  }

  private recordVisit(detail: PlaceDetail) {
    const tracks = [
      ...this.state.captures.map(row => ({ id: row.asset_id, original_filename: row.original_filename })),
      ...this.state.uncatalogued_originals,
    ].filter(row => row.original_filename.toLowerCase().endsWith('.gpx'));
    const checklist: Field[] = Object.entries(detail.checks).map(([key, entry]) => ({
      key: 'check_' + key, label: checks[key] + ' · ' + statusName(entry.status), type: 'check',
    }));
    this.form('Trip checklist and visit log', [
      ...checklist,
      { key: 'visited_on', label: 'Visit date', type: 'date', required: true },
      { key: 'route', label: 'Route taken', type: 'textarea', required: true, max: 2000 },
      { key: 'coverage', label: 'What you covered', type: 'textarea', required: true, max: 2000 },
      { key: 'conditions', label: 'Conditions and notes', type: 'textarea', max: 2000 },
      { key: 'outcome', label: 'Outcome', type: 'select', options: Object.entries(outcomes) },
      { key: 'track_asset', label: 'Saved GPX original', type: 'select',
        options: this.options(tracks, row => row.original_filename, 'Choose a saved track') },
      { key: 'track', label: 'Or upload a GPX track', type: 'file', accept: '.gpx' },
      { key: 'track_source', label: 'Track source', type: 'select', options: this.sourceOptions() },
    ], async data => {
      const track = data.get('track');
      let assetId = str(data, 'track_asset');
      if (track instanceof File && track.name) {
        if (assetId) throw new Error('Choose one saved or uploaded track.');
        if (!str(data, 'track_source')) throw new Error('Choose a source for the original track.');
        if (track.size > 1024 * 1024) throw new Error('GPX tracks must fit within 1 MiB.');
        assetId = await this.upload(str(data, 'track_source'), track, track.name);
        if (!assetId) throw new Error('Track upload canceled. Choose a track or save the visit without one.');
      }
      await this.post('places/' + detail.place.id + '/visits', {
        visited_on: str(data, 'visited_on'), route: str(data, 'route'), coverage: str(data, 'coverage'),
        conditions: str(data, 'conditions'), outcome: str(data, 'outcome'), asset_id: assetId,
        checklist: Object.keys(detail.checks).filter(key => data.has('check_' + key)),
      });
      await this.selectPlace(detail.place.id, false); this.message('Visit recorded.');
    }, 'Log visit');
  }

  private async download(format: string, placeId = '') {
    const query = new URLSearchParams({ format });
    if (placeId) query.set('place', placeId);
    const response = await this.fetchLocal(this.base() + '/export?' + query);
    if (!response.ok) throw new Error((await response.json()).error || 'Export failed');
    const url = URL.createObjectURL(await response.blob());
    const anchor = document.createElement('a'); anchor.href = url;
    anchor.download = format === 'zip' ? 'investigation-export.zip' : format === 'csv' ? 'facts.csv' : 'places.kml';
    anchor.click(); window.setTimeout(() => URL.revokeObjectURL(url), 10000);
    this.message('Local export prepared.');
  }
}
