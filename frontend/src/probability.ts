import { revalidateGeography, revalidationMessage } from './geo.js';

type Request = <T>(path: string, options?: RequestInit) => Promise<T>;
type Row = { id: string; [key: string]: unknown };
type Hypothesis = Row & { statement: string };
type Evidence = Row & { title: string; source_id: string; kind: string };
type Annotation = Row & { annotation_id: string; title: string; evidence_id: string | null; review_state: string; geometry_type: string };
type GeoModel = Row & { version: number; source_label: string; outside_reserve: number };
type GeoSummary = { regions: { region: string; probability: number }[]; outside_reserve: number };
type Scenario = { hypothesis_id: string; prior_weight: number; location_priors: Record<string, number> };
type Update = Row & { evidence_id: string; source_id: string; target: string; annotation_revision_id: string | null; dependency_group: string; independence_note: string; likelihoods: Record<string, number> };
type Summary = { hypotheses: { hypothesis_id: string; starting_share: number; result_share: number }[]; regions: { region: string; starting_share: number; result_share: number }[]; outside: { starting_share: number; result_share: number }; update_count: number; meaning: string };
type ModelList = Row & { needs_revalidation: boolean; version: number; parent_id: string | null; geographic_model_id: string; title: string };
type ModelDetail = { model: ModelList; scenarios: Scenario[]; updates: Update[]; summary: Summary };
type Sensitivity = { full: Summary; without_updates: Summary; leave_one_out: { update_id: string; evidence_id: string; hypotheses: Summary['hypotheses']; regions: Summary['regions']; outside: Summary['outside'] }[] };

const get = <T extends Element>(id: string) => document.getElementById(id) as unknown as T;
const addText = (parent: Element, value: string, tag = 'p') => {
  const node = document.createElement(tag); node.textContent = value; parent.append(node); return node;
};
const labelForRegion = (region: string) => region === 'conus' ? 'Lower 48 states' : region === 'alaska' ? 'Alaska' : 'Outside mapped areas';
const pct = (value: number) => `${(value * 100).toPrecision(4)}%`;

export class ProbabilityWorkspace {
  private request: Request;
  private activeInvestigation: () => string;
  private message: (value: string) => void;
  private busy: (value: boolean) => void;
  private showOnMap: (id: string, geographicId: string) => Promise<void>;
  private hypotheses: Hypothesis[] = [];
  private evidence: Evidence[] = [];
  private annotations: Annotation[] = [];
  private geoModels: GeoModel[] = [];
  private models: ModelList[] = [];
  private baseSummary: GeoSummary | null = null;
  private detail: ModelDetail | null = null;
  private currentInvestigation = '';

  constructor(request: Request, activeInvestigation: () => string, message: (value: string) => void,
              busy: (value: boolean) => void, showOnMap: (id: string, geographicId: string) => Promise<void>) {
    this.request = request; this.activeInvestigation = activeInvestigation; this.message = message;
    this.busy = busy; this.showOnMap = showOnMap;
    get<HTMLSelectElement>('probability-base-map').addEventListener('change', event => {
      const select = event.currentTarget as HTMLSelectElement;
      const mapId = select.value;
      if (get<HTMLFormElement>('probability-base-form').dataset.parentId) this.resetBaseForm();
      select.value = mapId;
      void this.loadBaseSummary();
    });
    get<HTMLButtonElement>('probability-cancel-revision').addEventListener('click', () => {
      this.resetBaseForm();
      void this.loadBaseSummary();
    });
    get<HTMLSelectElement>('probability-select').addEventListener('change', () => { void this.loadSelected(); });
    get<HTMLSelectElement>('probability-evidence').addEventListener('change', () => this.fillAnnotations());
    get<HTMLSelectElement>('probability-update-form').querySelector<HTMLSelectElement>('[name="target"]')!
      .addEventListener('change', () => this.fillAnnotations());
    get<HTMLFormElement>('probability-base-form').addEventListener('submit', event => { void this.saveBase(event); });
    get<HTMLFormElement>('probability-update-form').addEventListener('submit', event => { void this.saveUpdate(event); });
  }

  private base() { return `/api/investigations/${this.activeInvestigation()}`; }
  private async post<T>(path: string, payload: unknown): Promise<T> {
    return this.request<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  }
  private showError(error: unknown) { this.message(error instanceof Error ? error.message : 'Comparison failed'); }
  private options(id: string, rows: Row[], title: (row: Row) => string, prompt: string) {
    const select = get<HTMLSelectElement>(id); const previous = select.value; select.replaceChildren();
    const blank = document.createElement('option'); blank.value = ''; blank.textContent = prompt; select.append(blank);
    for (const row of rows) { const option = document.createElement('option'); option.value = row.id; option.textContent = title(row); select.append(option); }
    if (rows.some(row => row.id === previous)) select.value = previous;
  }

  async refresh(inv: string, preferred = '') {
    if (inv !== this.currentInvestigation) this.resetBaseForm();
    this.currentInvestigation = inv;
    if (!inv) { this.detail = null; return; }
    // The local server admits four requests at once; refresh in order so a map
    // viewport request can proceed without a transient 503 during navigation.
    const hypotheses = await this.request<Hypothesis[]>(`/api/investigations/${inv}/hypotheses`);
    const evidence = await this.request<Evidence[]>(`/api/investigations/${inv}/evidence`);
    const annotations = await this.request<Annotation[]>(`/api/investigations/${inv}/annotations`);
    const geoModels = await this.request<GeoModel[]>(`/api/investigations/${inv}/models`);
    const models = await this.request<ModelList[]>(`/api/investigations/${inv}/probability-models`);
    if (this.activeInvestigation() !== inv) return;
    this.hypotheses = hypotheses; this.evidence = evidence; this.annotations = annotations;
    this.geoModels = geoModels; this.models = models;
    this.options('probability-base-map', geoModels, row => `Version ${(row as GeoModel).version} · ${(row as GeoModel).source_label}`, 'Choose a saved map model');
    this.options('probability-select', models, row => `Version ${(row as ModelList).version} · ${(row as ModelList).title}`, 'Choose a comparison version');
    if (preferred) get<HTMLSelectElement>('probability-select').value = preferred;
    this.options('probability-evidence', evidence.filter(row => row.kind !== 'unknown'),
      row => (row as Evidence).title, 'Choose evidence');
    if (!get<HTMLFormElement>('probability-base-form').dataset.parentId) await this.loadBaseSummary();
    await this.loadSelected();
  }

  private async loadBaseSummary() {
    const modelId = get<HTMLSelectElement>('probability-base-map').value;
    if (!modelId) { this.baseSummary = null; get<HTMLElement>('probability-scenarios').replaceChildren(); return; }
    try {
      const summary = await this.request<GeoSummary>(`${this.base()}/models/${modelId}`);
      if (get<HTMLSelectElement>('probability-base-map').value !== modelId) return;
      this.baseSummary = summary; this.renderScenarios();
    } catch (error) { this.showError(error); }
  }

  private renderScenarios(selected?: Scenario[]) {
    const target = get<HTMLElement>('probability-scenarios'); target.replaceChildren();
    if (!this.baseSummary) return;
    if (!this.hypotheses.length) { addText(target, 'Add an idea to test before starting a comparison.', 'small'); return; }
    for (const hypothesis of this.hypotheses) {
      const prior = selected?.find(row => row.hypothesis_id === hypothesis.id);
      const card = document.createElement('div'); card.className = 'probability-scenario'; card.dataset.hypothesisId = hypothesis.id;
      const chosen = document.createElement('label');
      const checkbox = document.createElement('input'); checkbox.type = 'checkbox'; checkbox.name = 'chosen';
      checkbox.checked = Boolean(prior);
      checkbox.addEventListener('change', () => {
        const checked = Array.from(target.querySelectorAll<HTMLInputElement>('input[name="chosen"]')).filter(input => input.checked);
        for (const input of checked) {
          const row = input.closest<HTMLElement>('.probability-scenario')!;
          row.querySelector<HTMLInputElement>('[data-share="idea"]')!.value = String(1 / checked.length);
        }
      });
      chosen.append(checkbox, document.createTextNode(hypothesis.statement)); card.append(chosen);
      const weightLabel = document.createElement('label'); weightLabel.textContent = 'Starting share for this idea';
      const weight = document.createElement('input'); weight.type = 'number'; weight.min = '0'; weight.max = '1';
      weight.step = 'any'; weight.value = String(prior?.prior_weight ?? 1);
      weight.dataset.share = 'idea'; weightLabel.append(weight); card.append(weightLabel);
      for (const region of [...this.baseSummary.regions.map(row => row.region), 'outside']) {
        const field = document.createElement('label'); field.textContent = `Starting share: ${labelForRegion(region)}`;
        const input = document.createElement('input'); input.type = 'number'; input.min = '0'; input.max = '1';
        input.step = 'any'; input.dataset.region = region;
        input.value = String(prior?.location_priors[region] ?? (region === 'outside'
          ? this.baseSummary.outside_reserve
          : this.baseSummary.regions.find(row => row.region === region)?.probability ?? 0));
        field.append(input); card.append(field);
      }
      target.append(card);
    }
  }

  private selectedScenarios(): Scenario[] {
    const rows = Array.from(get<HTMLElement>('probability-scenarios').querySelectorAll<HTMLElement>('.probability-scenario'));
    return rows.filter(row => row.querySelector<HTMLInputElement>('input[name="chosen"]')?.checked).map(row => ({
      hypothesis_id: row.dataset.hypothesisId!,
      prior_weight: Number(row.querySelector<HTMLInputElement>('[data-share="idea"]')!.value),
      location_priors: Object.fromEntries(Array.from(row.querySelectorAll<HTMLInputElement>('[data-region]'))
        .map(input => [input.dataset.region!, Number(input.value)])),
    }));
  }

  private resetBaseForm() {
    const form = get<HTMLFormElement>('probability-base-form');
    delete form.dataset.parentId;
    form.reset(); this.baseSummary = null; this.renderScenarios();
    form.querySelector<HTMLButtonElement>('button[type="submit"]')!.textContent = 'Save starting version';
    get<HTMLButtonElement>('probability-cancel-revision').hidden = true;
  }

  private async saveBase(event: Event) {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    const data = new FormData(form);
    const parent = form.dataset.parentId || '';
    const title = String(data.get('title') || '').trim();
    const reason = String(data.get('reason') || '').trim();
    const scenarios = this.selectedScenarios();
    if (!scenarios.length || scenarios.length > 4) { this.message('Choose one to four ideas.'); return; }
    try {
      this.busy(true);
      const result = await this.post<{ id: string }>(parent
        ? `${this.base()}/probability-models/${parent}/versions`
        : `${this.base()}/probability-models`, parent
        ? { title, reason, scenarios }
        : { title, reason, geographic_model_id: get<HTMLSelectElement>('probability-base-map').value, scenarios });
      this.resetBaseForm();
      await this.refresh(this.activeInvestigation(), result.id);
      this.message('Comparison version saved. Its shares reflect the assumptions you entered.');
    } catch (error) { this.showError(error); } finally { this.busy(false); }
  }

  private async loadSelected() {
    const id = get<HTMLSelectElement>('probability-select').value;
    const summaryTarget = get<HTMLElement>('probability-summary');
    summaryTarget.replaceChildren();
    get<HTMLElement>('probability-updates').replaceChildren();
    get<HTMLElement>('probability-sensitivity').replaceChildren();
    const selected = this.models.find(row => row.id === id);
    get<HTMLFormElement>('probability-update-form').hidden = !id || Boolean(selected?.needs_revalidation);
    if (selected?.needs_revalidation) {
      this.detail = null;
      addText(summaryTarget, 'Re-validate this comparison to recompute it under the current geographic engine.', 'p');
      const button = document.createElement('button');
      button.type = 'button'; button.textContent = 'Re-validate comparison';
      button.addEventListener('click', async () => {
        try {
          this.busy(true);
          const result = await revalidateGeography(this.request, `${this.base()}/probability-models/${id}`);
          if (!result) return;
          await this.refresh(this.activeInvestigation(), result.id);
          this.message(revalidationMessage(result));
        } catch (error) { this.showError(error); } finally { this.busy(false); }
      });
      summaryTarget.append(button);
      return;
    }
    if (!id) { this.detail = null; addText(summaryTarget, 'Save a starting version, then choose it here.', 'small'); return; }
    try {
      const [detail, sensitivity] = await Promise.all([
        this.request<ModelDetail>(`${this.base()}/probability-models/${id}`),
        this.request<Sensitivity>(`${this.base()}/probability-models/${id}/sensitivity`),
      ]);
      if (get<HTMLSelectElement>('probability-select').value !== id) return;
      this.detail = detail;
      this.renderSummary(detail);
      this.renderUpdates(detail);
      this.renderSensitivity(sensitivity);
      this.fillAnnotations(); this.fillLikelihoods();
    } catch (error) { this.showError(error); }
  }

  private shareRow(parent: HTMLElement, label: string, starting: number, result: number) {
    const row = document.createElement('div'); row.className = 'probability-share';
    addText(row, label, 'strong');
    addText(row, `Start ${pct(starting)} → Result ${pct(result)}`, 'span');
    const track = document.createElement('div'); track.className = 'probability-track';
    const bar = document.createElement('div'); bar.className = 'probability-bar';
    bar.style.width = `${Math.min(100, Math.max(0, result * 100))}%`; track.append(bar); row.append(track); parent.append(row);
  }

  private renderSummary(detail: ModelDetail) {
    const target = get<HTMLElement>('probability-summary');
    addText(target, `Version ${detail.model.version}: ${detail.model.title}`, 'h4');
    addText(target, 'Shares below are conditional on the entered assumptions. They are not calibrated chances of finding anything.', 'small');
    addText(target, 'Ideas', 'h5');
    for (const item of detail.summary.hypotheses) {
      const name = this.hypotheses.find(row => row.id === item.hypothesis_id)?.statement || 'Saved idea';
      this.shareRow(target, name, item.starting_share, item.result_share);
    }
    addText(target, 'Places', 'h5');
    for (const item of detail.summary.regions) this.shareRow(target, labelForRegion(item.region), item.starting_share, item.result_share);
    this.shareRow(target, 'Outside mapped areas', detail.summary.outside.starting_share, detail.summary.outside.result_share);
    const controls = document.createElement('div'); controls.className = 'actions';
    const show = document.createElement('button'); show.type = 'button'; show.textContent = 'Show result on map';
    show.addEventListener('click', async () => {
      try {
        await this.showOnMap(detail.model.id, detail.model.geographic_model_id);
        get<HTMLElement>('geo-map').scrollIntoView({ behavior: 'smooth', block: 'center' });
      } catch (error) { this.showError(error); }
    }); controls.append(show);
    const revise = document.createElement('button'); revise.type = 'button'; revise.className = 'secondary';
    revise.textContent = 'Change starting shares in a new version';
    revise.addEventListener('click', async () => {
      get<HTMLSelectElement>('probability-base-map').value = detail.model.geographic_model_id;
      await this.loadBaseSummary();
      this.renderScenarios(detail.scenarios);
      const form = get<HTMLFormElement>('probability-base-form');
      form.dataset.parentId = detail.model.id;
      (form.elements.namedItem('title') as HTMLInputElement).value = `${detail.model.title} revised`.slice(0, 300);
      (form.elements.namedItem('reason') as HTMLTextAreaElement).value = '';
      form.querySelector<HTMLButtonElement>('button[type="submit"]')!.textContent = 'Save revised version';
      get<HTMLButtonElement>('probability-cancel-revision').hidden = false;
      form.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }); controls.append(revise); target.append(controls);
  }

  private renderUpdates(detail: ModelDetail) {
    const target = get<HTMLElement>('probability-updates');
    addText(target, `Evidence updates in this version: ${detail.updates.length}`, 'h4');
    if (!detail.updates.length) { addText(target, 'No evidence updates yet. This result equals the starting shares.', 'small'); return; }
    for (const update of detail.updates) {
      const item = document.createElement('div'); item.className = 'record';
      addText(item, this.evidence.find(row => row.id === update.evidence_id)?.title || 'Saved evidence', 'strong');
      addText(item, `${update.target === 'outside' ? 'Outside mapped areas' : 'Reviewed area'} · Group: ${update.dependency_group}`, 'small');
      addText(item, update.independence_note, 'small');
      const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'secondary';
      remove.textContent = 'Leave out in a new version';
      remove.addEventListener('click', async () => {
        const reason = window.prompt('Why leave this update out of the new version?');
        if (!reason?.trim()) return;
        try {
          this.busy(true);
          const result = await this.post<{ id: string }>(`${this.base()}/probability-models/${detail.model.id}/versions`, {
            title: `${detail.model.title} without update`.slice(0, 300),
            reason: reason.trim(), remove_update_ids: [update.id],
          });
          await this.refresh(this.activeInvestigation(), result.id);
          this.message('New version saved without that update. Earlier versions remain available.');
        } catch (error) { this.showError(error); } finally { this.busy(false); }
      });
      item.append(remove); target.append(item);
    }
  }

  private renderSensitivity(sensitivity: Sensitivity) {
    const target = get<HTMLElement>('probability-sensitivity');
    const details = document.createElement('details'); addText(details, 'What changes if an update is left out?', 'summary');
    if (!sensitivity.leave_one_out.length) addText(details, 'Add an evidence update to compare versions.');
    for (const item of sensitivity.leave_one_out) {
      const name = this.evidence.find(row => row.id === item.evidence_id)?.title || 'Saved evidence';
      addText(details, `Without “${name}”: ${item.hypotheses.map(row =>
        `${this.hypotheses.find(h => h.id === row.hypothesis_id)?.statement || 'Idea'} ${pct(row.result_share)}`).join(' · ')} · Outside ${pct(item.outside.result_share)}`);
    }
    target.append(details);
  }

  private fillAnnotations() {
    const form = get<HTMLFormElement>('probability-update-form');
    const target = form.querySelector<HTMLSelectElement>('[name="target"]')!.value;
    const select = get<HTMLSelectElement>('probability-annotation');
    const label = select.closest('label')!;
    label.hidden = target === 'outside';
    select.required = target === 'area';
    select.replaceChildren();
    const blank = document.createElement('option'); blank.value = ''; blank.textContent = 'Choose a reviewed area note'; select.append(blank);
    if (target === 'outside') return;
    const evidenceId = get<HTMLSelectElement>('probability-evidence').value;
    for (const row of this.annotations.filter(row => row.review_state === 'accept' &&
        row.evidence_id === evidenceId && ['Polygon', 'MultiPolygon'].includes(row.geometry_type))) {
      const option = document.createElement('option'); option.value = row.id; option.textContent = row.title; select.append(option);
    }
  }

  private fillLikelihoods() {
    const target = get<HTMLElement>('probability-likelihoods'); target.replaceChildren();
    for (const scenario of this.detail?.scenarios || []) {
      const label = document.createElement('label');
      label.textContent = `Likelihood ratio if “${this.hypotheses.find(row => row.id === scenario.hypothesis_id)?.statement || 'saved idea'}” is true`;
      const input = document.createElement('input'); input.type = 'number'; input.min = '0.0001'; input.max = '10000';
      input.step = 'any'; input.required = true; input.value = '1'; input.dataset.hypothesisId = scenario.hypothesis_id;
      label.append(input); target.append(label);
    }
  }

  private async saveUpdate(event: Event) {
    event.preventDefault();
    if (!this.detail) return;
    const form = event.currentTarget as HTMLFormElement; const data = new FormData(form);
    const update = {
      evidence_id: String(data.get('evidence_id') || ''),
      target: String(data.get('target') || ''),
      annotation_revision_id: String(data.get('annotation_revision_id') || '') || null,
      dependency_group: String(data.get('dependency_group') || ''),
      independence_note: String(data.get('independence_note') || ''),
      likelihoods: Object.fromEntries(Array.from(get<HTMLElement>('probability-likelihoods')
        .querySelectorAll<HTMLInputElement>('[data-hypothesis-id]'))
        .map(input => [input.dataset.hypothesisId!, Number(input.value)])),
    };
    if (update.target === 'outside') update.annotation_revision_id = null;
    try {
      this.busy(true);
      const result = await this.post<{ id: string }>(`${this.base()}/probability-models/${this.detail.model.id}/versions`, {
        title: String(data.get('title') || ''), reason: String(data.get('reason') || ''),
        add_updates: [update],
      });
      form.reset();
      await this.refresh(this.activeInvestigation(), result.id);
      this.message('Evidence update saved in a new version. Compare it with the previous version.');
    } catch (error) { this.showError(error); } finally { this.busy(false); }
  }
}
