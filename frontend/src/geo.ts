type Request = <T>(path: string, options?: RequestInit) => Promise<T>;
type GeoShape = { type: string; coordinates?: unknown; geometries?: GeoShape[] };
type Boundary = { id: string; version: number; region: string; crs: string; source_label: string; projected_area_m2: number };
type Grid = { id: string; boundary_id: string; resolution_m: number; outside_reserve: number };
type GridDetail = Grid & { crs: string; boundary_version: number; projected_bounds: number[]; projected_boundary: GeoShape; boundary_area_m2: number; model_label: string };
type Cell = { id: string; projected_geometry: GeoShape; projected_bounds: number[]; centroid_projected: number[]; centroid_lonlat: number[]; nominal_area_m2: number; effective_area_m2: number; prior_probability: number; outside_reserve: number; status: string };
type View = [number, number, number, number];

const svgNS = 'http://www.w3.org/2000/svg';
const get = <T extends Element>(id: string): T => document.querySelector<T>(`#${id}`)!;
const text = (parent: HTMLElement, value: string, tag = 'p') => {
  const item = document.createElement(tag); item.textContent = value; parent.append(item); return item;
};
function pathFor(shape: GeoShape): string {
  const ringPath = (ring: number[][]) => ring.map((point, index) => `${index ? 'L' : 'M'}${point[0]},${-point[1]}`).join(' ') + ' Z';
  if (shape.type === 'Polygon') return (shape.coordinates as number[][][]).map(ringPath).join(' ');
  if (shape.type === 'MultiPolygon') return (shape.coordinates as number[][][][]).flatMap(polygon => polygon.map(ringPath)).join(' ');
  if (shape.type === 'GeometryCollection') return (shape.geometries || []).map(pathFor).join(' ');
  return '';
}
function percent(value: number): string {
  const amount = value * 100;
  return amount > 0 && amount < 0.0001 ? `${amount.toExponential(2)}%` : `${amount.toPrecision(4)}%`;
}

export class GeoWorkspace {
  private request: Request;
  private activeInvestigation: () => string;
  private message: (value: string) => void;
  private busy: (value: boolean) => void;
  private boundaries: Boundary[] = [];
  private grids: Grid[] = [];
  private detail: GridDetail | null = null;
  private cells: Cell[] = [];
  private view: View | null = null;
  private generation = 0;
  private timer = 0;
  private drag: { x: number; y: number; view: View } | null = null;
  private dragMoved = false;

  constructor(request: Request, activeInvestigation: () => string, message: (value: string) => void, busy: (value: boolean) => void) {
    this.request = request; this.activeInvestigation = activeInvestigation; this.message = message; this.busy = busy;
    get<HTMLFormElement>('boundary-form').addEventListener('submit', event => { void this.createBoundary(event); });
    get<HTMLFormElement>('grid-form').addEventListener('submit', event => { void this.createGrid(event); });
    get<HTMLSelectElement>('boundary-select').addEventListener('change', () => {
      this.fillGrids(''); void this.loadGrid().catch(error => this.message(error instanceof Error ? error.message : 'Grid failed'));
    });
    get<HTMLSelectElement>('grid-select').addEventListener('change', () => {
      void this.loadGrid().catch(error => this.message(error instanceof Error ? error.message : 'Grid failed'));
    });
    get<HTMLButtonElement>('geo-zoom-in').addEventListener('click', () => this.zoom(0.5));
    get<HTMLButtonElement>('geo-zoom-out').addEventListener('click', () => this.zoom(2));
    get<HTMLButtonElement>('geo-fit').addEventListener('click', () => this.fit());
    const map = get<SVGSVGElement>('geo-map');
    map.addEventListener('wheel', event => { event.preventDefault(); this.zoom(event.deltaY > 0 ? 1.5 : 1 / 1.5); }, { passive: false });
    map.addEventListener('pointerdown', event => {
      if (!this.view) return;
      this.drag = { x: event.clientX, y: event.clientY, view: [...this.view] as View };
      this.dragMoved = false;
    });
    map.addEventListener('pointermove', event => {
      if (!this.drag) return;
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

  async refresh(inv: string, chooseBoundary = '', chooseGrid = '') {
    get<HTMLElement>('geography-workspace').hidden = !inv;
    this.generation++;
    if (!inv) { this.detail = null; this.cells = []; this.view = null; this.draw(); return; }
    const boundarySelect = get<HTMLSelectElement>('boundary-select');
    const gridSelect = get<HTMLSelectElement>('grid-select');
    const previousBoundary = chooseBoundary || boundarySelect.value;
    const previousGrid = chooseGrid || gridSelect.value;
    this.boundaries = await this.request<Boundary[]>(`/api/investigations/${inv}/boundaries`);
    this.grids = await this.request<Grid[]>(`/api/investigations/${inv}/grids`);
    this.fillBoundaries(previousBoundary);
    this.fillGrids(previousGrid);
    await this.loadGrid();
  }

  private fillBoundaries(preferred: string) {
    const select = get<HTMLSelectElement>('boundary-select'); select.replaceChildren();
    const blank = document.createElement('option'); blank.value = ''; blank.textContent = 'Choose a boundary'; select.append(blank);
    for (const row of this.boundaries) {
      const option = document.createElement('option'); option.value = row.id;
      option.textContent = `v${row.version} · ${row.source_label} · ${row.crs}`; select.append(option);
    }
    select.value = this.boundaries.some(row => row.id === preferred) ? preferred : '';
  }

  private fillGrids(preferred: string) {
    const boundary = get<HTMLSelectElement>('boundary-select').value;
    const select = get<HTMLSelectElement>('grid-select'); select.replaceChildren();
    const blank = document.createElement('option'); blank.value = ''; blank.textContent = 'Choose a grid'; select.append(blank);
    for (const row of this.grids.filter(item => item.boundary_id === boundary)) {
      const option = document.createElement('option'); option.value = row.id;
      option.textContent = `${row.resolution_m} m cells · ${(row.outside_reserve * 100).toPrecision(3)}% outside`; select.append(option);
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
      form.reset(); await this.refresh(inv, result.id); this.message('Synthetic boundary version saved. Create a grid to view cells.');
    } catch (error) { this.message(error instanceof Error ? error.message : 'Boundary failed'); }
    finally { this.busy(false); }
  }

  private async createGrid(event: Event) {
    event.preventDefault();
    const boundaryId = get<HTMLSelectElement>('boundary-select').value;
    if (!boundaryId) { this.message('Choose a boundary first.'); return; }
    const data = new FormData(event.currentTarget as HTMLFormElement);
    const inv = this.activeInvestigation();
    try {
      this.busy(true);
      const result = await this.request<{ id: string }>(`/api/investigations/${inv}/grids`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ boundary_id: boundaryId, resolution_m: Number(data.get('resolution_m')),
          outside_reserve: Number(data.get('outside_reserve')) }),
      });
      await this.refresh(inv, boundaryId, result.id); this.message('Initial-prior grid created. Zoom in to inspect cells.');
    } catch (error) { this.message(error instanceof Error ? error.message : 'Grid failed'); }
    finally { this.busy(false); }
  }

  private async loadGrid() {
    const gridId = get<HTMLSelectElement>('grid-select').value;
    const inv = this.activeInvestigation();
    if (!gridId || !inv) {
      this.detail = null; this.cells = []; this.view = null; this.draw();
      get<HTMLElement>('geo-map-note').textContent = this.boundaries.length ? 'Choose a boundary and create or select a grid.' : 'Add a synthetic boundary to begin.';
      return;
    }
    const priorGrid = this.detail?.id;
    const detail = await this.request<GridDetail>(`/api/investigations/${inv}/grids/${gridId}`);
    if (this.activeInvestigation() !== inv || get<HTMLSelectElement>('grid-select').value !== gridId) return;
    this.detail = detail;
    if (priorGrid !== gridId || !this.view) this.fit();
    else { this.draw(); this.scheduleCells(); }
  }

  private fit() {
    if (!this.detail) return;
    const [xmin, ymin, xmax, ymax] = this.detail.projected_bounds;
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
      get<HTMLElement>('geo-map-note').textContent = 'Zoom in to show cells; each request is limited to 400 candidates.';
      return;
    }
    const params = new URLSearchParams({ xmin: String(view[0]), ymin: String(view[1]), xmax: String(view[2]), ymax: String(view[3]) });
    try {
      const cells = await this.request<Cell[]>(`/api/investigations/${this.activeInvestigation()}/grids/${detail.id}/cells?${params}`);
      if (generation !== this.generation || this.detail?.id !== detail.id) return;
      this.cells = cells; this.draw();
      get<HTMLElement>('geo-map-note').textContent = `${cells.length} visible cells · ${detail.crs} · ${(detail.outside_reserve * 100).toPrecision(3)}% outside reserve · uncalibrated initial prior`;
    } catch (error) {
      if (generation === this.generation) get<HTMLElement>('geo-map-note').textContent = error instanceof Error ? error.message : 'Map request failed';
    }
  }

  private draw() {
    const svg = get<SVGSVGElement>('geo-map'); svg.replaceChildren();
    if (!this.detail || !this.view) return;
    const [xmin, ymin, xmax, ymax] = this.view;
    svg.setAttribute('viewBox', `${xmin} ${-ymax} ${xmax - xmin} ${ymax - ymin}`);
    const boundary = document.createElementNS(svgNS, 'path');
    boundary.setAttribute('d', pathFor(this.detail.projected_boundary));
    boundary.setAttribute('fill', '#dbece5'); boundary.setAttribute('fill-rule', 'evenodd');
    boundary.setAttribute('stroke', '#205a4c'); boundary.setAttribute('stroke-width', String((xmax - xmin) / 700));
    svg.append(boundary);
    const labelCells = this.cells.length <= 64 && (xmax - xmin) / this.detail.resolution_m < 12;
    for (const cell of this.cells) {
      const path = document.createElementNS(svgNS, 'path'); path.classList.add('geo-cell');
      path.setAttribute('d', pathFor(cell.projected_geometry)); path.setAttribute('fill-rule', 'evenodd');
      path.setAttribute('fill', '#277ab1'); path.setAttribute('fill-opacity', '0.38');
      path.setAttribute('stroke', '#245a74'); path.setAttribute('stroke-width', String((xmax - xmin) / 1200));
      path.addEventListener('click', () => { if (!this.dragMoved) this.inspect(cell); });
      svg.append(path);
      if (labelCells) {
        const label = document.createElementNS(svgNS, 'text');
        label.setAttribute('x', String(cell.centroid_projected[0]));
        label.setAttribute('y', String(-cell.centroid_projected[1]));
        label.setAttribute('font-size', String(this.detail.resolution_m * 0.15));
        label.setAttribute('text-anchor', 'middle'); label.setAttribute('fill', '#173b4c');
        label.setAttribute('pointer-events', 'none'); label.textContent = percent(cell.prior_probability);
        svg.append(label);
      }
    }
  }

  private inspect(cell: Cell) {
    const target = get<HTMLElement>('geo-cell-info'); target.replaceChildren();
    text(target, `Cell ${cell.id}`, 'strong');
    text(target, `Centroid: ${cell.centroid_lonlat[1].toFixed(5)}° N, ${cell.centroid_lonlat[0].toFixed(5)}° E`);
    text(target, `Nominal area: ${(cell.nominal_area_m2 / 1_000_000).toPrecision(4)} km²`);
    text(target, `Eligible area in boundary: ${(cell.effective_area_m2 / 1_000_000).toPrecision(4)} km²`);
    text(target, `Initial prior: ${percent(cell.prior_probability)}`);
    text(target, `Outside reserve: ${(cell.outside_reserve * 100).toPrecision(3)}%`);
    text(target, `Status: ${cell.status}. No geographic evidence or analytical updates yet.`);
  }
}
