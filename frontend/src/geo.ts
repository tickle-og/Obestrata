type Request = <T>(path: string, options?: RequestInit) => Promise<T>;
type GeoShape = { type: string; coordinates?: unknown; geometries?: GeoShape[] };
type UpgradeStatus = { needs_revalidation: boolean };
type Boundary = UpgradeStatus & { id: string; version: number; region: string; crs: string; source_label: string; projected_area_m2: number; source_format?: string; available_for_model: boolean };
type Grid = UpgradeStatus & { id: string; boundary_id: string; resolution_m: number; outside_reserve: number };
type GridDetail = Grid & { crs: string; region: string; boundary_version: number; projected_bounds: number[]; projected_boundary: GeoShape; boundary_area_m2?: number; eligible_area_m2?: number; region_probability?: number; candidate_cell_upper_bound?: number; model_label: string };
type Cell = { id: string; projected_geometry: GeoShape; projected_bounds: number[]; centroid_projected: number[]; centroid_lonlat: number[]; nominal_area_m2: number; effective_area_m2: number; prior_probability: number; starting_share?: number; result_share?: number; outside_result_share?: number; outside_reserve: number; status: string };
type Model = UpgradeStatus & { id: string; version: number; resolution_m: number; outside_reserve: number; source_label: string };
type ModelSummary = Model & { regions: { region: string; weight: number; eligible_area_m2: number; probability: number }[] };
type ReferenceLayer = UpgradeStatus & { id: string; region: string; source_label: string; source_format: string };
type ReferenceDetail = ReferenceLayer & { crs: string; projected_geometry: GeoShape };
type View = [number, number, number, number];
type DrawingExtent = Pick<GridDetail, 'projected_bounds' | 'projected_boundary'>;

const svgNS = 'http://www.w3.org/2000/svg';
const get = <T extends Element>(id: string): T => document.querySelector<T>(`#${id}`)!;
const text = (parent: HTMLElement, value: string, tag = 'p') => {
  const item = document.createElement(tag); item.textContent = value; parent.append(item); return item;
};
function pathFor(shape: GeoShape): string {
  const ringPath = (ring: number[][]) => ring.map((point, index) => `${index ? 'L' : 'M'}${point[0]},${-point[1]}`).join(' ') + ' Z';
  if (shape.type === 'Polygon') return (shape.coordinates as number[][][]).map(ringPath).join(' ');
  if (shape.type === 'MultiPolygon') return (shape.coordinates as number[][][][]).flatMap(polygon => polygon.map(ringPath)).join(' ');
  if (shape.type === 'LineString') return (shape.coordinates as number[][]).map((point, index) => `${index ? 'L' : 'M'}${point[0]},${-point[1]}`).join(' ');
  if (shape.type === 'MultiLineString') return (shape.coordinates as number[][][]).map(line => pathFor({ type: 'LineString', coordinates: line })).join(' ');
  if (shape.type === 'GeometryCollection') return (shape.geometries || []).map(pathFor).join(' ');
  return '';
}
function percent(value: number): string {
  const amount = value * 100;
  return amount > 0 && amount < 0.0001 ? `${amount.toExponential(2)}%` : `${amount.toPrecision(4)}%`;
}

type Revalidated = { id: string; boundary_id?: string; areas: { region: string; previous_m2: number; current_m2: number; difference_m2: number }[] };

export async function revalidateGeography(request: Request, recordPath: string) {
  if (!window.confirm('Create a version using the current geographic engine? The original version will be retained.')) return null;
  return request<Revalidated>(`${recordPath}/revalidate`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
  });
}

export function revalidationMessage(result: Revalidated) {
  const formatter = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 7 });
  const areas = result.areas.map(area => {
    const region = area.region === 'conus' ? 'Lower 48 states' : 'Alaska';
    return `${region}: ${formatter.format(area.previous_m2)} → ${formatter.format(area.current_m2)} m² (change ${formatter.format(area.difference_m2)} m²)`;
  });
  return ['Re-validated version saved.', ...areas].join(' ');
}

export class GeoWorkspace {
  private request: Request;
  private activeInvestigation: () => string;
  private message: (value: string) => void;
  private busy: (value: boolean) => void;
  private boundaries: Boundary[] = [];
  private grids: Grid[] = [];
  private models: Model[] = [];
  private layers: ReferenceLayer[] = [];
  private detail: GridDetail | null = null;
  private reference: ReferenceDetail | null = null;
  private annotation: { region: string; title: string; geometry: GeoShape; review: string } | null = null;
  private probabilityModelId = '';
  private probabilityBaseModelId = '';
  private cells: Cell[] = [];
  private view: View | null = null;
  private generation = 0;
  private timer = 0;
  private drag: { x: number; y: number; view: View } | null = null;
  private dragMoved = false;
  private drawing: [number, number][] | null = null;
  private drawingRegion = '';
  private drawingExtent: DrawingExtent | null = null;
  private preDrawingView: View | null = null;
  private preDrawingNote = '';
  private currentInvestigation = '';

  constructor(request: Request, activeInvestigation: () => string, message: (value: string) => void, busy: (value: boolean) => void) {
    this.request = request; this.activeInvestigation = activeInvestigation; this.message = message; this.busy = busy;
    get<HTMLFormElement>('boundary-form').addEventListener('submit', event => { void this.createBoundary(event); });
    get<HTMLFormElement>('grid-form').addEventListener('submit', event => { void this.createGrid(event); });
    get<HTMLFormElement>('model-form').addEventListener('submit', event => { void this.createModel(event); });
    get<HTMLFormElement>('reference-form').addEventListener('submit', event => { void this.createReference(event); });
    get<HTMLFormElement>('geopackage-form').addEventListener('submit', event => { void this.importGeopackage(event); });
    get<HTMLSelectElement>('boundary-select').addEventListener('change', () => {
      this.fillGrids(''); void this.loadGrid().catch(error => this.message(error instanceof Error ? error.message : 'Grid failed'));
    });
    get<HTMLSelectElement>('grid-select').addEventListener('change', () => {
      this.clearProbability();
      if (get<HTMLSelectElement>('grid-select').value) get<HTMLSelectElement>('model-select').value = '';
      void this.loadGrid().catch(error => this.message(error instanceof Error ? error.message : 'Grid failed'));
    });
    get<HTMLSelectElement>('model-select').addEventListener('change', () => {
      this.clearProbability();
      if (get<HTMLSelectElement>('model-select').value) get<HTMLSelectElement>('grid-select').value = '';
      void this.loadGrid().catch(error => this.message(error instanceof Error ? error.message : 'Model failed'));
    });
    get<HTMLSelectElement>('model-region').addEventListener('change', () => {
      void this.loadGrid().catch(error => this.message(error instanceof Error ? error.message : 'Region failed'));
    });
    get<HTMLSelectElement>('reference-select').addEventListener('change', () => {
      void this.loadReference().catch(error => this.message(error instanceof Error ? error.message : 'Layer failed'));
    });
    get<HTMLButtonElement>('geo-draw-start').addEventListener('click', () => { void this.startDrawing(); });
    get<HTMLButtonElement>('geo-draw-undo').addEventListener('click', () => {
      if (this.drawing?.pop()) this.updateDrawing();
    });
    window.addEventListener('keydown', event => {
      if (event.key === 'Escape' && this.drawing && !document.querySelector('dialog[open]')) {
        event.preventDefault(); this.cancelDrawing();
      }
    });
    get<HTMLButtonElement>('geo-draw-finish').addEventListener('click', () => { void this.finishDrawing(); });
    get<HTMLButtonElement>('geo-draw-cancel').addEventListener('click', () => this.cancelDrawing());
    get<HTMLButtonElement>('geo-zoom-in').addEventListener('click', () => this.zoom(0.5));
    get<HTMLButtonElement>('geo-zoom-out').addEventListener('click', () => this.zoom(2));
    get<HTMLButtonElement>('geo-fit').addEventListener('click', () => this.fit());
    for (const [selectId, buttonId, kind] of [
      ['boundary-select', 'revalidate-boundary', 'boundaries'],
      ['grid-select', 'revalidate-grid', 'grids'],
      ['model-select', 'revalidate-model', 'models'],
      ['reference-select', 'revalidate-reference', 'reference-layers'],
    ]) {
      const select = get<HTMLSelectElement>(selectId);
      select.addEventListener('change', () => this.updateRevalidationControls());
      get<HTMLButtonElement>(buttonId).addEventListener('click', () => { void this.revalidate(kind, select.value); });
    }
    const map = get<SVGSVGElement>('geo-map');
    map.addEventListener('click', event => {
      if (!this.drawing || !this.view) return;
      const position = map.createSVGPoint(); position.x = event.clientX; position.y = event.clientY;
      const matrix = map.getScreenCTM(); if (!matrix) return;
      const point = position.matrixTransform(matrix.inverse());
      this.drawing.push([point.x, -point.y]); this.updateDrawing();
    });
    map.addEventListener('wheel', event => { event.preventDefault(); this.zoom(event.deltaY > 0 ? 1.5 : 1 / 1.5); }, { passive: false });
    map.addEventListener('pointerdown', event => {
      if (!this.view || this.drawing) return;
      this.drag = { x: event.clientX, y: event.clientY, view: [...this.view] as View };
      this.dragMoved = false;
    });
    map.addEventListener('pointermove', event => {
      if (!this.drag || this.drawing) return;
      const dx = event.clientX - this.drag.x, dy = event.clientY - this.drag.y;
      if (!this.dragMoved && Math.abs(dx) + Math.abs(dy) > 3) {
        this.dragMoved = true;
        map.setPointerCapture(event.pointerId);
      }
      const rect = map.getBoundingClientRect();
      const units = Math.max((this.drag.view[2] - this.drag.view[0]) / rect.width,
                             (this.drag.view[3] - this.drag.view[1]) / rect.height);
      const shiftX = dx * units, shiftY = dy * units;
      this.view = [this.drag.view[0] - shiftX, this.drag.view[1] + shiftY,
                   this.drag.view[2] - shiftX, this.drag.view[3] + shiftY];
      this.draw();
    });
    map.addEventListener('pointerup', () => { if (this.dragMoved) this.scheduleCells(); this.drag = null; });
    map.addEventListener('pointercancel', () => { this.drag = null; });
  }

  async refresh(inv: string, chooseBoundary = '', chooseGrid = '', chooseModel = '', chooseLayer = '') {
    if (inv !== this.currentInvestigation) {
      this.currentInvestigation = inv;
      this.clearProbability();
      this.endDrawing();
      this.detail = null; this.reference = null; this.annotation = null; this.cells = []; this.view = null; this.draw();
    }
    get<HTMLElement>('geography-workspace').hidden = !inv;
    this.generation++;
    if (!inv) { this.detail = null; this.reference = null; this.cells = []; this.view = null; this.draw(); return; }
    const boundarySelect = get<HTMLSelectElement>('boundary-select');
    const gridSelect = get<HTMLSelectElement>('grid-select');
    const modelSelect = get<HTMLSelectElement>('model-select');
    const layerSelect = get<HTMLSelectElement>('reference-select');
    const previousBoundary = chooseBoundary || boundarySelect.value;
    const previousGrid = chooseGrid || gridSelect.value;
    const previousModel = chooseModel || modelSelect.value;
    const previousLayer = chooseLayer || layerSelect.value;
    this.boundaries = await this.request<Boundary[]>(`/api/investigations/${inv}/boundaries`);
    this.grids = await this.request<Grid[]>(`/api/investigations/${inv}/grids`);
    this.models = await this.request<Model[]>(`/api/investigations/${inv}/models`);
    this.layers = await this.request<ReferenceLayer[]>(`/api/investigations/${inv}/reference-layers`);
    this.fillBoundaries(previousBoundary);
    this.fillGrids(previousGrid);
    this.fillModels(previousModel);
    this.fillLayers(previousLayer);
    if (chooseModel) gridSelect.value = '';
    this.updateRevalidationControls();
    await this.loadGrid();
  }

  showAnnotation(note: { region: string; title: string; projected_geometry: GeoShape; review_state: string }) {
    this.annotation = { region: note.region, title: note.title, geometry: note.projected_geometry, review: note.review_state };
    const regionSelect = get<HTMLSelectElement>('model-region');
    if (this.detail?.region !== note.region && get<HTMLSelectElement>('model-select').value &&
        Array.from(regionSelect.options).some(option => option.value === note.region)) {
      regionSelect.value = note.region;
      void this.loadGrid().catch(error => this.message(error instanceof Error ? error.message : 'Could not show map note'));
    }
    this.draw();
    this.message(this.detail?.region === note.region ? `Showing map note: ${note.title}` : `Opening the ${note.region === 'conus' ? 'lower 48 states' : 'Alaska'} map. If there is no map for that part, choose one first.`);
  }

  private clearProbability() {
    this.probabilityModelId = ''; this.probabilityBaseModelId = '';
    get<HTMLElement>('map-result-legend').hidden = true;
  }

  async showProbabilityModel(modelId: string, geographicModelId: string) {
    const select = get<HTMLSelectElement>('model-select');
    if (!this.models.some(row => row.id === geographicModelId)) throw new Error('The starting map model is unavailable');
    window.clearTimeout(this.timer);
    this.generation++;
    this.cells = []; this.draw();
    get<HTMLElement>('geo-cell-info').textContent = 'Select a visible square.';
    this.probabilityModelId = modelId; this.probabilityBaseModelId = geographicModelId;
    get<HTMLElement>('map-result-legend').hidden = false;
    select.value = geographicModelId;
    get<HTMLSelectElement>('grid-select').value = '';
    await this.loadGrid();
    this.scheduleCells();
    this.message('Showing conditional result on the map. Select a square to compare starting and result shares.');
  }

  private updateRevalidationControls() {
    const fields: readonly (readonly [string, string, readonly (UpgradeStatus & { id: string })[]])[] = [
      ['boundary-select', 'revalidate-boundary', this.boundaries],
      ['grid-select', 'revalidate-grid', this.grids],
      ['model-select', 'revalidate-model', this.models],
      ['reference-select', 'revalidate-reference', this.layers],
    ] as const;
    for (const [selectId, buttonId, rows] of fields) {
      const id = get<HTMLSelectElement>(selectId).value;
      get<HTMLButtonElement>(buttonId).hidden = !rows.find(row => row.id === id)?.needs_revalidation;
    }
  }

  private async revalidate(kind: string, id: string) {
    if (!id) return;
    const inv = this.activeInvestigation();
    try {
      this.busy(true);
      const result = await revalidateGeography(this.request, `/api/investigations/${inv}/${kind}/${id}`);
      if (!result) return;
      await this.refresh(inv, result.boundary_id || (kind === 'boundaries' ? result.id : ''),
        kind === 'grids' ? result.id : '', kind === 'models' ? result.id : '',
        kind === 'reference-layers' ? result.id : '');
      if (kind === 'models') window.dispatchEvent(new Event('bme:map-models-changed'));
      this.message(revalidationMessage(result));
    } catch (error) { this.message(error instanceof Error ? error.message : 'Re-validation failed'); }
    finally { this.busy(false); }
  }

  private fillBoundaries(preferred: string) {
    const select = get<HTMLSelectElement>('boundary-select'); select.replaceChildren();
    const blank = document.createElement('option'); blank.value = ''; blank.textContent = 'Choose an area'; select.append(blank);
    for (const row of this.boundaries) {
      const option = document.createElement('option'); option.value = row.id;
      option.textContent = `Version ${row.version} · ${row.source_label}`; select.append(option);
    }
    select.value = this.boundaries.some(row => row.id === preferred) ? preferred : '';
    for (const region of ['conus', 'alaska']) {
      for (const role of ['boundary', 'exclusion']) {
        const target = get<HTMLSelectElement>(`model-${region}-${role}`);
        const previous = target.value;
        const previousExclusions = Array.from(target.selectedOptions, option => option.value);
        target.replaceChildren();
        if (role === 'boundary') {
          const blank = document.createElement('option'); blank.value = '';
          blank.textContent = 'Leave out this part'; target.append(blank);
        }
        for (const row of this.boundaries.filter(item => item.region === region && (role !== 'exclusion' || item.available_for_model))) {
          const option = document.createElement('option'); option.value = row.id;
          option.textContent = `Version ${row.version} · ${row.source_label}`;
          if (role === 'exclusion') option.selected = previousExclusions.includes(row.id);
          target.append(option);
        }
        if (role === 'boundary') target.value = this.boundaries.some(item => item.id === previous && item.region === region) ? previous : '';
      }
    }
  }

  private fillModels(preferred: string) {
    const select = get<HTMLSelectElement>('model-select'); select.replaceChildren();
    const blank = document.createElement('option'); blank.value = ''; blank.textContent = 'Use one area map'; select.append(blank);
    for (const row of this.models) {
      const option = document.createElement('option'); option.value = row.id;
      option.textContent = `Version ${row.version} · ${row.source_label}`; select.append(option);
    }
    select.value = this.models.some(row => row.id === preferred) ? preferred : '';
  }

  private fillLayers(preferred: string) {
    const select = get<HTMLSelectElement>('reference-select'); select.replaceChildren();
    const blank = document.createElement('option'); blank.value = ''; blank.textContent = 'No background layer'; select.append(blank);
    for (const row of this.layers) {
      const option = document.createElement('option'); option.value = row.id;
      option.textContent = `${row.region === 'conus' ? 'Lower 48 states' : 'Alaska'} · ${row.source_label}`; select.append(option);
    }
    select.value = this.layers.some(row => row.id === preferred) ? preferred : '';
  }

  private fillGrids(preferred: string) {
    const boundary = get<HTMLSelectElement>('boundary-select').value;
    const select = get<HTMLSelectElement>('grid-select'); select.replaceChildren();
    const blank = document.createElement('option'); blank.value = ''; blank.textContent = 'Choose an initial map'; select.append(blank);
    for (const row of this.grids.filter(item => item.boundary_id === boundary)) {
      const option = document.createElement('option'); option.value = row.id;
      option.textContent = `${row.resolution_m} m squares · ${(row.outside_reserve * 100).toPrecision(3)}% outside`; select.append(option);
    }
    select.value = this.grids.some(row => row.id === preferred && row.boundary_id === boundary) ? preferred : '';
  }

  private async createBoundary(event: Event) {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    const data = new FormData(form);
    const file = get<HTMLInputElement>('boundary-file').files?.[0];
    try {
      this.busy(true);
      let raw = String(data.get('geojson') || '').trim();
      if (file) {
        if (file.size > 60 * 1024) throw new Error('GeoJSON file exceeds 60 KiB');
        raw = await file.text();
      }
      if (!raw || raw.length > 60 * 1024) throw new Error('Provide a synthetic GeoJSON boundary under 60 KiB');
      const geojson = JSON.parse(raw);
      const inv = this.activeInvestigation();
      const result = await this.request<{ id: string }>(`/api/investigations/${inv}/boundaries`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ region: data.get('region'), source_label: data.get('source_label'),
          justification: data.get('justification'), uncertainty_m: Number(data.get('uncertainty_m')), geojson }),
      });
      form.reset(); await this.refresh(inv, result.id); this.message('Example area saved. Make an initial map to view its squares.');
    } catch (error) { this.message(error instanceof Error ? error.message : 'Boundary failed'); }
    finally { this.busy(false); }
  }

  private async createGrid(event: Event) {
    event.preventDefault();
    const boundaryId = get<HTMLSelectElement>('boundary-select').value;
    if (!boundaryId) { this.message('Choose an area first.'); return; }
    const data = new FormData(event.currentTarget as HTMLFormElement);
    const inv = this.activeInvestigation();
    try {
      this.busy(true);
      const result = await this.request<{ id: string }>(`/api/investigations/${inv}/grids`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ boundary_id: boundaryId, resolution_m: Number(data.get('resolution_m')),
          outside_reserve: Number(data.get('outside_reserve')) }),
      });
      await this.refresh(inv, boundaryId, result.id); this.message('Initial map saved. Zoom in to inspect its squares.');
    } catch (error) { this.message(error instanceof Error ? error.message : 'Grid failed'); }
    finally { this.busy(false); }
  }

  private async createModel(event: Event) {
    event.preventDefault();
    const inv = this.activeInvestigation();
    const form = event.currentTarget as HTMLFormElement;
    const data = new FormData(form);
    const regions = ['conus', 'alaska'].flatMap(region => {
      const boundary = get<HTMLSelectElement>(`model-${region}-boundary`).value;
      if (!boundary) return [];
      const exclusionIds = Array.from(get<HTMLSelectElement>(`model-${region}-exclusion`).selectedOptions, option => option.value);
      const weight = Number(get<HTMLInputElement>(`model-${region}-weight`).value);
      return [{ region, boundary_id: boundary, exclusion_ids: exclusionIds, weight }];
    });
    if (regions.length === 1) regions[0].weight = 1;
    try {
      this.busy(true);
      const result = await this.request<{ id: string }>(`/api/investigations/${inv}/models`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source_label: data.get('source_label'), justification: data.get('justification'),
          resolution_m: Number(data.get('resolution_m')), outside_reserve: Number(data.get('outside_reserve')), regions }),
      });
      await this.refresh(inv, '', '', result.id);
      window.dispatchEvent(new Event('bme:map-models-changed'));
      this.message('New map model saved. Choose a part of the country to inspect it.');
    } catch (error) { this.message(error instanceof Error ? error.message : 'Model failed'); }
    finally { this.busy(false); }
  }

  private async createReference(event: Event) {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    const data = new FormData(form);
    const file = get<HTMLInputElement>('reference-file').files?.[0];
    try {
      this.busy(true);
      let raw = String(data.get('geojson') || '').trim();
      if (file) {
        if (file.size > 60 * 1024) throw new Error('Reference GeoJSON exceeds 60 KiB');
        raw = await file.text();
      }
      if (!raw || raw.length > 60 * 1024) throw new Error('Provide synthetic GeoJSON under 60 KiB');
      const inv = this.activeInvestigation();
      const result = await this.request<{ id: string }>(`/api/investigations/${inv}/reference-layers`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source_label: data.get('source_label'), region: data.get('region'), geojson: JSON.parse(raw) }),
      });
      form.reset(); await this.refresh(inv, '', '', '', result.id);
      this.message('Offline reference layer saved. It appears over the matching region.');
    } catch (error) { this.message(error instanceof Error ? error.message : 'Layer failed'); }
    finally { this.busy(false); }
  }

  private async importGeopackage(event: Event) {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    const data = new FormData(form);
    const file = get<HTMLInputElement>('geopackage-file').files?.[0];
    if (!file) { this.message('Choose a synthetic GeoPackage file.'); return; }
    if (file.size > 2 * 1024 * 1024) { this.message('GeoPackage exceeds 2 MiB.'); return; }
    const inv = this.activeInvestigation();
    try {
      this.busy(true);
      const result = await this.request<{ id: string }>(`/api/investigations/${inv}/geopackage`, {
        method: 'POST', body: file,
        headers: { 'Content-Type': 'application/geopackage+sqlite3',
          'X-BME-Purpose': String(data.get('purpose') || ''), 'X-BME-Region': String(data.get('region') || ''),
          'X-BME-Source-Label': encodeURIComponent(String(data.get('source_label') || '')), 'X-BME-Table': encodeURIComponent(String(data.get('table_name') || '')),
          'X-BME-Justification': encodeURIComponent(String(data.get('justification') || '')),
          'X-BME-Uncertainty-M': String(data.get('uncertainty_m') || '0') },
      });
      form.reset();
      if (data.get('purpose') === 'boundary') await this.refresh(inv, result.id);
      else await this.refresh(inv, '', '', '', result.id);
      this.message('Synthetic GeoPackage geometry imported and source hash recorded.');
    } catch (error) { this.message(error instanceof Error ? error.message : 'GeoPackage failed'); }
    finally { this.busy(false); }
  }

  private async startDrawing() {
    if (this.drawing) return;
    const regionChoice = get<HTMLSelectElement>('geo-draw-region').value;
    const region = regionChoice || this.detail?.region;
    if (!region) { this.message('Choose a drawing region first.'); return; }
    const inv = this.activeInvestigation();
    try {
      this.busy(true);
      const extent = regionChoice
        ? await this.request<DrawingExtent>(`/api/geography/regions/${region}`)
        : null;
      if (this.activeInvestigation() !== inv) return;
      this.preDrawingView = this.view;
      this.preDrawingNote = get<HTMLElement>('geo-map-note').textContent || '';
      this.drawing = []; this.drawingRegion = region; this.drawingExtent = extent;
      window.clearTimeout(this.timer); this.generation++;
      get<SVGSVGElement>('geo-map').classList.add('drawing');
      if (extent) this.fit();
      this.updateDrawing();
    } catch (error) { this.message(error instanceof Error ? error.message : 'Drawing failed'); }
    finally { this.busy(false); }
  }

  private updateDrawing() {
    const count = this.drawing?.length ?? 0;
    get<HTMLButtonElement>('geo-draw-undo').hidden = count === 0;
    get<HTMLElement>('geo-map-note').textContent = count
      ? `${count} corners chosen. Select Save drawing when ready.`
      : 'Click at least three corners in the area. Press Escape to cancel.';
    this.draw();
  }

  private endDrawing() {
    if (!this.drawing) return;
    this.drawing = null; this.drawingExtent = null; this.view = this.preDrawingView;
    get<SVGSVGElement>('geo-map').classList.remove('drawing');
    get<HTMLButtonElement>('geo-draw-undo').hidden = true;
    get<HTMLElement>('geo-map-note').textContent = this.preDrawingNote;
    this.draw();
  }

  private cancelDrawing() {
    this.endDrawing();
    this.scheduleCells();
    this.message('Drawing canceled.');
  }

  private async finishDrawing() {
    if (!this.drawing || this.drawing.length < 3) {
      this.message('Draw at least three corners in the selected part.'); return;
    }
    const source = get<HTMLInputElement>('geo-draw-source').value.trim();
    const justification = get<HTMLInputElement>('geo-draw-justification').value.trim();
    if (!source || !justification) { this.message('Give the drawing a name and reason.'); return; }
    const inv = this.activeInvestigation();
    try {
      this.busy(true);
      const result = await this.request<{ id: string }>(`/api/investigations/${inv}/drawn-boundaries`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ region: this.drawingRegion, projected_points: this.drawing,
          source_label: source, justification,
          uncertainty_m: Number(get<HTMLInputElement>('geo-draw-uncertainty').value) }),
      });
      this.endDrawing();
      await this.refresh(inv, result.id);
      this.message('Drawn area saved. You can use it in a new map model.');
    } catch (error) { this.message(error instanceof Error ? error.message : 'Drawing failed'); }
    finally { this.busy(false); }
  }

  private async loadGrid() {
    const modelId = get<HTMLSelectElement>('model-select').value;
    if (modelId) {
      await this.loadModel(modelId);
      return;
    }
    get<HTMLElement>('geo-model-summary').textContent = 'No combined map model selected.';
    get<HTMLSelectElement>('model-region').replaceChildren();
    const gridId = get<HTMLSelectElement>('grid-select').value;
    const inv = this.activeInvestigation();
    const needsRevalidation = this.grids.find(row => row.id === gridId)?.needs_revalidation;
    if (!gridId || !inv || needsRevalidation) {
      this.detail = null; this.reference = null; this.cells = []; this.view = null; this.draw();
      get<HTMLElement>('geo-map-note').textContent = needsRevalidation ? 'Re-validate this initial map to use the current geographic engine.' : this.boundaries.length ? 'Choose an area and make or select an initial map.' : 'Add an invented example area to begin.';
      return;
    }
    const priorGrid = this.detail?.id;
    const detail = await this.request<GridDetail>(`/api/investigations/${inv}/grids/${gridId}`);
    if (this.activeInvestigation() !== inv || get<HTMLSelectElement>('grid-select').value !== gridId) return;
    this.detail = detail;
    if (priorGrid !== gridId || !this.view) this.fit();
    else { this.draw(); this.scheduleCells(); }
    await this.loadReference();
  }

  private async loadModel(modelId: string) {
    const inv = this.activeInvestigation();
    if (this.models.find(row => row.id === modelId)?.needs_revalidation) {
      this.detail = null; this.reference = null; this.cells = []; this.view = null; this.generation++;
      get<HTMLSelectElement>('model-region').replaceChildren();
      get<HTMLElement>('geo-model-summary').textContent = 'Re-validate this map model to use the current geographic engine.';
      get<HTMLElement>('geo-map-note').textContent = 'No map for this version under the current engine.';
      this.draw(); return;
    }
    const summary = await this.request<ModelSummary>(`/api/investigations/${inv}/models/${modelId}`);
    if (this.activeInvestigation() !== inv || get<HTMLSelectElement>('model-select').value !== modelId) return;
    const select = get<HTMLSelectElement>('model-region');
    const priorRegion = select.value;
    select.replaceChildren();
    for (const row of summary.regions) {
      const option = document.createElement('option'); option.value = row.region;
      option.textContent = `${row.region === 'conus' ? 'Lower 48 states' : 'Alaska'} · ${percent(row.probability)} initial share`; select.append(option);
    }
    select.value = summary.regions.some(row => row.region === priorRegion) ? priorRegion : summary.regions[0].region;
    get<HTMLElement>('geo-model-summary').textContent = summary.regions.map(row =>
      `${row.region === 'conus' ? 'Lower 48 states' : 'Alaska'}: ${percent(row.probability)} initial share (${(row.eligible_area_m2 / 1_000_000).toPrecision(5)} km² included)`
    ).join(' · ') + ` · Outside these areas: ${percent(summary.outside_reserve)}`;
    const region = select.value;
    const previous = `${this.detail?.id}:${this.detail?.region}`;
    const detail = await this.request<GridDetail>(`/api/investigations/${inv}/models/${modelId}/regions/${region}`);
    if (this.activeInvestigation() !== inv || get<HTMLSelectElement>('model-select').value !== modelId || select.value !== region) return;
    this.detail = detail;
    if (previous !== `${modelId}:${region}` || !this.view) this.fit();
    else { this.draw(); this.scheduleCells(); }
    await this.loadReference();
  }

  private async loadReference() {
    const id = get<HTMLSelectElement>('reference-select').value;
    const row = this.layers.find(item => item.id === id);
    if (!row || row.needs_revalidation || !this.detail || row.region !== this.detail.region) {
      this.reference = null; this.draw(); return;
    }
    const inv = this.activeInvestigation();
    const detail = await this.request<ReferenceDetail>(`/api/investigations/${inv}/reference-layers/${id}`);
    if (this.activeInvestigation() !== inv || get<HTMLSelectElement>('reference-select').value !== id || this.detail?.region !== row.region) return;
    this.reference = detail; this.draw();
  }

  private fit() {
    const extent = this.drawingExtent || this.detail;
    if (!extent) return;
    const [xmin, ymin, xmax, ymax] = extent.projected_bounds;
    const pad = Math.max(xmax - xmin, ymax - ymin) * 0.08;
    this.view = [xmin - pad, ymin - pad, xmax + pad, ymax + pad];
    this.draw(); this.scheduleCells();
  }

  private zoom(factor: number) {
    if (!this.view) return;
    const [xmin, ymin, xmax, ymax] = this.view;
    const cx = (xmin + xmax) / 2, cy = (ymin + ymax) / 2;
    const width = (xmax - xmin) * factor, height = (ymax - ymin) * factor;
    if (width < 20 || height < 20 || width > 20_000_000 || height > 20_000_000) return;
    this.view = [cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2];
    this.draw(); this.scheduleCells();
  }

  private scheduleCells() {
    window.clearTimeout(this.timer);
    this.generation++;
    if (this.drawing) return;
    this.cells = []; this.draw();
    this.timer = window.setTimeout(() => { void this.fetchCells(); }, 150);
  }

  private async fetchCells() {
    if (!this.detail || !this.view) return;
    const detail = this.detail, view = this.view, generation = ++this.generation;
    const [bx0, by0, bx1, by1] = detail.projected_bounds;
    const width = Math.max(0, Math.min(view[2], bx1) - Math.max(view[0], bx0));
    const height = Math.max(0, Math.min(view[3], by1) - Math.max(view[1], by0));
    const estimate = (Math.ceil(width / detail.resolution_m) + 1) * (Math.ceil(height / detail.resolution_m) + 1);
    if (estimate > 400) {
      get<HTMLElement>('geo-map-note').textContent = 'Zoom in to show map squares. Up to 400 are shown at once.';
      return;
    }
    const params = new URLSearchParams({ xmin: String(view[0]), ymin: String(view[1]), xmax: String(view[2]), ymax: String(view[3]) });
    try {
      const base = get<HTMLSelectElement>('model-select').value
        ? this.probabilityModelId && this.probabilityBaseModelId === detail.id
          ? `/api/investigations/${this.activeInvestigation()}/probability-models/${this.probabilityModelId}/regions/${detail.region}`
          : `/api/investigations/${this.activeInvestigation()}/models/${detail.id}/regions/${detail.region}`
        : `/api/investigations/${this.activeInvestigation()}/grids/${detail.id}`;
      const cells = await this.request<Cell[]>(`${base}/cells?${params}`);
      if (generation !== this.generation || this.detail?.id !== detail.id) return;
      this.cells = cells; this.draw();
      get<HTMLElement>('geo-map-note').textContent = `${cells.length} visible squares · ${detail.region === 'conus' ? 'Lower 48 states' : 'Alaska'} · ${this.probabilityModelId ? 'Conditional result under entered assumptions; not a calibrated finding' : `${detail.region_probability === undefined ? '' : `${percent(detail.region_probability)} initial share here · `}${percent(detail.outside_reserve)} left for places outside · initial estimate only`}`;
    } catch (error) {
      if (generation === this.generation) get<HTMLElement>('geo-map-note').textContent = error instanceof Error ? error.message : 'Map request failed';
    }
  }

  private draw() {
    const svg = get<SVGSVGElement>('geo-map'); svg.replaceChildren();
    const extent = this.drawingExtent || this.detail;
    if (!extent || !this.view) return;
    const [xmin, ymin, xmax, ymax] = this.view;
    svg.setAttribute('viewBox', `${xmin} ${-ymax} ${xmax - xmin} ${ymax - ymin}`);
    const boundary = document.createElementNS(svgNS, 'path');
    boundary.setAttribute('d', pathFor(extent.projected_boundary));
    boundary.setAttribute('fill', '#dbece5'); boundary.setAttribute('fill-rule', 'evenodd');
    boundary.setAttribute('stroke', '#205a4c'); boundary.setAttribute('stroke-width', String((xmax - xmin) / 700));
    svg.append(boundary);
    const detail = this.drawingExtent ? null : this.detail;
    if (this.reference && this.reference.region === detail?.region) {
      const reference = document.createElementNS(svgNS, 'path'); reference.classList.add('geo-reference');
      reference.setAttribute('d', pathFor(this.reference.projected_geometry)); svg.append(reference);
    }
    const labelCells = detail !== null && this.cells.length <= 64 && (xmax - xmin) / detail.resolution_m < 12;
    for (const cell of detail ? this.cells : []) {
      const path = document.createElementNS(svgNS, 'path'); path.classList.add('geo-cell');
      path.setAttribute('d', pathFor(cell.projected_geometry)); path.setAttribute('fill-rule', 'evenodd');
      path.setAttribute('fill', cell.result_share === undefined ? '#277ab1' : '#7042a4'); path.setAttribute('fill-opacity', '0.46');
      path.setAttribute('stroke', '#245a74'); path.setAttribute('stroke-width', String((xmax - xmin) / 1200));
      path.addEventListener('click', () => { if (!this.dragMoved && !this.drawing) this.inspect(cell); });
      svg.append(path);
      if (labelCells && detail) {
        const label = document.createElementNS(svgNS, 'text');
        label.setAttribute('x', String(cell.centroid_projected[0]));
        label.setAttribute('y', String(-cell.centroid_projected[1]));
        label.setAttribute('font-size', String(detail.resolution_m * 0.15));
        label.setAttribute('text-anchor', 'middle'); label.setAttribute('fill', '#173b4c');
        label.setAttribute('pointer-events', 'none'); label.textContent = percent(cell.result_share ?? cell.prior_probability);
        svg.append(label);
      }
    }
    if (this.annotation && this.annotation.region === detail?.region) {
      if (this.annotation.geometry.type === 'Point') {
        const [x, y] = this.annotation.geometry.coordinates as number[];
        const point = document.createElementNS(svgNS, 'circle'); point.classList.add('geo-annotation');
        point.setAttribute('cx', String(x)); point.setAttribute('cy', String(-y));
        point.setAttribute('r', String((xmax - xmin) / 130)); svg.append(point);
      } else {
        const path = document.createElementNS(svgNS, 'path'); path.classList.add('geo-annotation');
        path.setAttribute('d', pathFor(this.annotation.geometry)); path.setAttribute('fill-rule', 'evenodd'); svg.append(path);
      }
    }
    if (this.drawing && this.drawing.length) {
      const preview = document.createElementNS(svgNS, 'path'); preview.classList.add('geo-draw-preview');
      preview.setAttribute('d', this.drawing.map(([x, y], index) => `${index ? 'L' : 'M'}${x},${-y}`).join(' ') + (this.drawing.length > 2 ? ' Z' : ''));
      svg.append(preview);
    }
  }

  private inspect(cell: Cell) {
    const target = get<HTMLElement>('geo-cell-info'); target.replaceChildren();
    text(target, `Map square ${cell.id}`, 'strong');
    text(target, `Center: ${cell.centroid_lonlat[1].toFixed(5)}° latitude, ${cell.centroid_lonlat[0].toFixed(5)}° longitude`);
    text(target, `Whole square: ${(cell.nominal_area_m2 / 1_000_000).toPrecision(4)} km²`);
    text(target, `Part inside the area: ${(cell.effective_area_m2 / 1_000_000).toPrecision(4)} km²`);
    if (cell.starting_share !== undefined && cell.result_share !== undefined && cell.outside_result_share !== undefined) {
      text(target, `Comparison starting share: ${percent(cell.starting_share)}`);
      text(target, `Result share under entered assumptions: ${percent(cell.result_share)}`);
      text(target, `Comparison result outside mapped areas: ${percent(cell.outside_result_share)}`);
    } else {
      text(target, `Initial area share: ${percent(cell.prior_probability)}`);
      text(target, `Share left for places outside: ${percent(cell.outside_reserve)}`);
    }
    if (cell.result_share === undefined) text(target, 'Status: not yet investigated. The base map shows the initial estimate.');
    else text(target, 'Result uses the selected comparison and its saved evidence updates.');
  }
}
