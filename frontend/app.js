/* ═══════════════════════════════════════════════════════════════════
   VRP SOLVER — Frontend Application
   ═══════════════════════════════════════════════════════════════════ */

const API_BASE = 'http://localhost:5000';

const ROUTE_COLORS = [
  '#f5a623','#4ade80','#60a5fa','#f87171',
  '#a78bfa','#34d399','#fb923c','#e879f9'
];

// ══════════════════════════════════════════════════════════════════════
// STATE
// ══════════════════════════════════════════════════════════════════════
const state = {
  nodes: [],
  nextNodeId: 0,
  depotId: null,
  mode: 'add',
  solution: null,
  solutionVehicles: [],   // vehicles metadata returned from API
  solving: false,
  editingNodeId: null,

  // Heterogeneous fleet
  fleet: [
    { id: 0, label: 'Truck 1', capacity_kg: 50,   mileage_kmpl: 60 },
    { id: 1, label: 'Truck 2', capacity_kg: 100,  mileage_kmpl: 50 },
    { id: 2, label: 'Truck 3', capacity_kg: 250,  mileage_kmpl: 40 },
    { id: 3, label: 'Truck 4', capacity_kg: 500,  mileage_kmpl: 20 },
    { id: 4, label: 'Truck 5', capacity_kg: 1000, mileage_kmpl: 15 },
    { id: 5, label: 'Truck 6', capacity_kg: 2000, mileage_kmpl: 12 },
    { id: 6, label: 'Truck 7', capacity_kg: 5000, mileage_kmpl: 9 }
  ],
  nextTruckId: 1,

  speedSegments: [
    { start: '08:00', end: '12:00', speed: 60 },
    { start: '12:00', end: '17:00', speed: 80 },
    { start: '17:00', end: '20:00', speed: 50 },
  ]
};

// ══════════════════════════════════════════════════════════════════════
// CANVAS SETUP
// ══════════════════════════════════════════════════════════════════════
const canvas = document.getElementById('vrpCanvas');
const ctx    = canvas.getContext('2d');

function resizeCanvas() {
  const wrapper = canvas.parentElement;
  canvas.width  = wrapper.clientWidth;
  canvas.height = wrapper.clientHeight;
  render();
}
window.addEventListener('resize', resizeCanvas);
resizeCanvas();

// ══════════════════════════════════════════════════════════════════════
// CANVAS INTERACTIONS
// ══════════════════════════════════════════════════════════════════════
const NODE_RADIUS = 10;
const HIT_RADIUS  = 14;

function getCanvasPos(e) {
  const rect = canvas.getBoundingClientRect();
  return { x: e.clientX - rect.left, y: e.clientY - rect.top };
}

function nodeAt(x, y) {
  for (let i = state.nodes.length - 1; i >= 0; i--) {
    const n = state.nodes[i];
    if (Math.hypot(n.x - x, n.y - y) <= HIT_RADIUS) return n;
  }
  return null;
}

canvas.addEventListener('click', (e) => {
  const { x, y } = getCanvasPos(e);
  const hit = nodeAt(x, y);
  if      (state.mode === 'add')    { if (!hit) addNode(x, y); }
  else if (state.mode === 'depot')  { if (hit) setDepot(hit.id); }
  else if (state.mode === 'edit')   { if (hit) openEditModal(hit.id); }
  else if (state.mode === 'delete') { if (hit) deleteNode(hit.id); }
});

canvas.addEventListener('contextmenu', (e) => {
  e.preventDefault();
  const { x, y } = getCanvasPos(e);
  const hit = nodeAt(x, y);
  if (hit && hit.id === state.depotId) { state.depotId = null; render(); updateHeaderStats(); }
  else if (hit) openEditModal(hit.id);
});

canvas.addEventListener('mousemove', (e) => {
  const { x, y } = getCanvasPos(e);
  const hit = nodeAt(x, y);
  canvas.style.cursor = state.mode === 'add'
    ? (hit ? 'not-allowed' : 'crosshair')
    : (hit ? 'pointer' : 'default');
});

// ══════════════════════════════════════════════════════════════════════
// NODE OPERATIONS
// ══════════════════════════════════════════════════════════════════════
function addNode(x, y) {
  const id    = state.nextNodeId++;
  const label = id === 0 ? 'Depot' : `N${id}`;
  state.nodes.push({
    id, x, y,
    demand: id === 0 ? 0 : 0,   // user fills in demand
    earliest: 480,
    latest: 1200,
    serviceTime: 0,
    label,
    hasTW: false
  });
  if (state.nodes.length === 1) {
    state.depotId = id;
    showToast('First node set as depot', 'success');
  }
  render();
  updateHeaderStats();
  updateNodesList();
}

function deleteNode(id) {
  state.nodes = state.nodes.filter(n => n.id !== id);
  if (state.depotId === id) state.depotId = null;
  state.solution = null;
  render();
  updateHeaderStats();
  updateNodesList();
}

function setDepot(id) {
  state.depotId = id;
  const n = state.nodes.find(n => n.id === id);
  if (n && n.label === `N${id}`) n.label = 'Depot';
  showToast('Depot set', 'success');
  render();
  updateHeaderStats();
  updateNodesList();
}

// ══════════════════════════════════════════════════════════════════════
// RENDERING
// ══════════════════════════════════════════════════════════════════════
function render() {
  const W = canvas.width, H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  drawGrid(W, H);
  if (state.solution) drawRoutes();
  state.nodes.forEach(n => drawNode(n));
}

function drawGrid(W, H) {
  ctx.strokeStyle = 'rgba(37, 43, 61, 0.6)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let x = 0; x <= W; x += 40) { ctx.moveTo(x, 0); ctx.lineTo(x, H); }
  for (let y = 0; y <= H; y += 40) { ctx.moveTo(0, y); ctx.lineTo(W, y); }
  ctx.stroke();
}

function drawRoutes() {
  state.solution.routes.forEach((route, rIdx) => {
    if (route.node_ids.length <= 2) return;
    const color = ROUTE_COLORS[route.vehicle_id % ROUTE_COLORS.length];

    ctx.strokeStyle = color;
    ctx.lineWidth = 2.5;
    ctx.setLineDash([]);
    ctx.globalAlpha = 0.8;
    ctx.beginPath();
    route.node_ids.forEach((nid, i) => {
      const node = getDisplayNode(nid);
      if (!node) return;
      i === 0 ? ctx.moveTo(node.x, node.y) : ctx.lineTo(node.x, node.y);
    });
    ctx.stroke();

    for (let i = 0; i < route.node_ids.length - 1; i++) {
      const a = getDisplayNode(route.node_ids[i]);
      const b = getDisplayNode(route.node_ids[i + 1]);
      if (a && b) drawArrow(a.x, a.y, b.x, b.y, color);
    }
    ctx.globalAlpha = 1;
  });
  ctx.setLineDash([]);
}

// Map solver-reindexed node id → canvas node (depot is id 0 in solver)
function getDisplayNode(solverId) {
  if (solverId === 0) return state.nodes.find(n => n.id === state.depotId);
  // customers were reindexed 1..n in order of appearance
  const customers = state.nodes.filter(n => n.id !== state.depotId);
  return customers[solverId - 1] || null;
}

function drawArrow(x1, y1, x2, y2, color) {
  const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
  const angle = Math.atan2(y2 - y1, x2 - x1);
  const len = 7;
  ctx.save();
  ctx.translate(mx, my);
  ctx.rotate(angle);
  ctx.fillStyle = color;
  ctx.globalAlpha = 0.7;
  ctx.beginPath();
  ctx.moveTo(len, 0);
  ctx.lineTo(-len * 0.6, -len * 0.5);
  ctx.lineTo(-len * 0.6,  len * 0.5);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function drawNode(node) {
  const isDepot = node.id === state.depotId;
  const r = isDepot ? 13 : NODE_RADIUS;

  let nodeColor = '#6b7499';
  if (state.solution) {
    state.solution.routes.forEach((route, rIdx) => {
      const displayIds = route.node_ids.map(sid => {
        const dn = getDisplayNode(sid);
        return dn ? dn.id : -1;
      });
      if (displayIds.includes(node.id)) {
        nodeColor = ROUTE_COLORS[route.vehicle_id % ROUTE_COLORS.length];
      }
    });
  }

  ctx.save();
  ctx.shadowColor = isDepot ? '#f5a623' : nodeColor;
  ctx.shadowBlur  = isDepot ? 16 : (state.solution ? 10 : 4);

  ctx.beginPath();
  ctx.arc(node.x, node.y, r, 0, Math.PI * 2);
  ctx.fillStyle = isDepot ? '#f5a623' : (state.solution ? nodeColor : '#1c2030');
  ctx.fill();
  ctx.shadowBlur = 0;

  ctx.strokeStyle = isDepot ? '#fff' : nodeColor;
  ctx.lineWidth   = isDepot ? 2.5 : 1.5;
  ctx.stroke();
  ctx.restore();

  // Time-window ring
  if (node.hasTW && !isDepot) {
    ctx.beginPath();
    ctx.arc(node.x, node.y, r + 4, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(96, 165, 250, 0.5)';
    ctx.lineWidth = 1.5;
    ctx.setLineDash([3, 3]);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  // Depot house icon
  if (isDepot) {
    ctx.fillStyle = '#000';
    ctx.font = 'bold 10px JetBrains Mono, monospace';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('⌂', node.x, node.y);
  }

  // Node label
  ctx.fillStyle = '#eef1fa';
  ctx.font = `${isDepot ? '600' : '500'} 9px JetBrains Mono, monospace`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  ctx.fillText(node.label, node.x, node.y + r + 4);

  // Demand badge — shown for customer nodes with demand > 0
  if (!isDepot && node.demand > 0) {
    const demandText = node.demand >= 1000
      ? `${(node.demand / 1000).toFixed(1)}t`
      : `${node.demand}kg`;

    // Small pill below label
    const labelY = node.y + r + 14;
    ctx.font = '8px JetBrains Mono, monospace';
    const tw = ctx.measureText(demandText).width;
    const px = 4, py = 2;
    const bw = tw + px * 2, bh = 11;

    ctx.fillStyle = 'rgba(245, 166, 35, 0.15)';
    ctx.strokeStyle = 'rgba(245, 166, 35, 0.4)';
    ctx.lineWidth = 0.8;
    roundRect(ctx, node.x - bw / 2, labelY, bw, bh, 3);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = '#f5a623';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    ctx.fillText(demandText, node.x, labelY + py);
  }
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

// ══════════════════════════════════════════════════════════════════════
// SOLVE
// ══════════════════════════════════════════════════════════════════════
async function solve() {
  if (state.solving) return;
  if (state.nodes.length < 2) { showToast('Place at least 2 nodes first', 'error'); return; }
  if (state.depotId === null)  { showToast('Set a depot first (use SET DEPOT mode)', 'error'); return; }
  if (state.fleet.length === 0){ showToast('Add at least one truck', 'error'); return; }

  state.solving = true;
  setSolveLoading(true);

  try {
    const payload = buildPayload();
    const resp = await fetch(`${API_BASE}/api/solve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    
    // Handle non-200 responses (e.g., 400 for capacity errors)
    if (!resp.ok) {
      const data = await resp.json();
      showToast(data.message || 'Error from backend', 'error');
      return;
    }
    
    const data = await resp.json();

    if (data.status === 'error') {
      showToast('Solver error: ' + data.message, 'error');
      console.error(data.traceback);
      return;
    }

    state.solution         = data.solution;
    state.solutionVehicles = data.vehicles || [];

    updateVariantBadge(data.variant);
    updateCostDisplay(data.solution, data.objective);
    renderRoutesPanel(data.solution, data.objective, data.vehicles || []);
    renderSchedulePanel(data.solution);
    render();

    const msg = data.status === 'infeasible'
      ? `⚠ Infeasible — try adding trucks or relaxing constraints`
      : `✓ Solved · ${data.stats.iterations} iters · algo: ${data.stats.algorithm?.toUpperCase()}`;
    showToast(msg, data.status === 'infeasible' ? 'error' : 'success');

  } catch (err) {
    showToast('Connection error — is the backend running on port 5000?', 'error');
    console.error(err);
  } finally {
    state.solving = false;
    setSolveLoading(false);
  }
}

function buildPayload() {
  const depotNode    = state.nodes.find(n => n.id === state.depotId);
  const customerNodes = state.nodes.filter(n => n.id !== state.depotId);

  // Reindex: depot → 0, customers → 1..n
  const nodes = [depotNode, ...customerNodes].map((n, idx) => ({
    id:           idx,
    x:            n.x,
    y:            n.y,
    demand:       n.demand,
    earliest:     n.hasTW ? n.earliest : 0,
    latest:       n.hasTW ? n.latest   : 1e9,
    service_time: n.serviceTime,
    label:        n.label
  }));

  // Fleet — use as-is from state (already have capacity_kg, mileage_kmpl)
  const vehicles = state.fleet.map((t, idx) => ({
    id:           idx,
    capacity_kg:  t.capacity_kg,
    mileage_kmpl: t.mileage_kmpl,
    label:        t.label,
    start_node_id: 0,
    end_node_id:   0
  }));

  const objective      = document.querySelector('input[name="objective"]:checked').value;
  const enableWH       = document.getElementById('enableWorkHours').checked;
  const enableSpeed    = document.getElementById('enableSpeedProfile').checked;
  const maxRouteRaw    = document.getElementById('maxRouteTime').value;

  return {
    nodes,
    vehicles,
    objective,
    speed_segments: enableSpeed ? state.speedSegments.map(s => ({
      start: timeToMins(s.start),
      end:   timeToMins(s.end),
      speed: parseFloat(s.speed)
    })) : [],
    default_speed:   parseFloat(document.getElementById('defaultSpeed').value)   || 60,
    day_start:       enableWH ? timeToMins(document.getElementById('dayStart').value) : 0,
    day_end:         enableWH ? timeToMins(document.getElementById('dayEnd').value)   : 1e9,
    max_route_time:  maxRouteRaw ? parseFloat(maxRouteRaw) : 1e9,
    distance_scale:  parseFloat(document.getElementById('distanceScale').value)  || 0.1,
    algorithm:       document.getElementById('algorithmSelect').value,
    max_iterations:  parseInt(document.getElementById('maxIterations').value)    || 50,
    time_limit:      parseInt(document.getElementById('timeLimit').value)        || 12
  };
}

// ══════════════════════════════════════════════════════════════════════
// FLEET MANAGEMENT
// ══════════════════════════════════════════════════════════════════════
function renderFleet() {
  const list = document.getElementById('fleetList');
  list.innerHTML = '';

  state.fleet.forEach((truck, idx) => {
    const color = ROUTE_COLORS[idx % ROUTE_COLORS.length];
    const card  = document.createElement('div');
    card.className = 'truck-card';

    card.innerHTML = `
      <div class="truck-card-header">
        <div class="truck-color-dot" style="background:${color}"></div>
        <input class="truck-name-input" type="text" value="${truck.label}" data-id="${truck.id}" data-field="label" />
        ${state.fleet.length > 1
          ? `<button class="btn-icon" data-remove="${truck.id}" title="Remove truck">✕</button>`
          : ''}
      </div>
      <div class="truck-card-body">
        <div class="truck-field">
          <span class="truck-field-label">Capacity</span>
          <input class="truck-field-input" type="number" min="1" value="${truck.capacity_kg}"
            data-id="${truck.id}" data-field="capacity_kg" />
          <span class="truck-field-unit">kg</span>
        </div>
        <div class="truck-field">
          <span class="truck-field-label">Mileage</span>
          <input class="truck-field-input" type="number" min="0.1" step="0.1" value="${truck.mileage_kmpl}"
            data-id="${truck.id}" data-field="mileage_kmpl" />
          <span class="truck-field-unit">km/L</span>
        </div>
      </div>
    `;
    list.appendChild(card);
  });

  // Events: field changes
  list.querySelectorAll('[data-field]').forEach(input => {
    input.addEventListener('change', (e) => {
      const tid   = parseInt(e.target.dataset.id);
      const field = e.target.dataset.field;
      const truck = state.fleet.find(t => t.id === tid);
      if (!truck) return;
      truck[field] = field === 'label' ? e.target.value : parseFloat(e.target.value);
      updateHeaderStats();
    });
  });

  // Events: remove
  list.querySelectorAll('[data-remove]').forEach(btn => {
    btn.addEventListener('click', (e) => {
      const tid = parseInt(e.target.dataset.remove);
      state.fleet = state.fleet.filter(t => t.id !== tid);
      renderFleet();
      updateHeaderStats();
    });
  });

  updateHeaderStats();
}

document.getElementById('btnAddTruck').addEventListener('click', () => {
  if (state.fleet.length >= 10) { showToast('Maximum 10 trucks', 'error'); return; }
  const id = state.nextTruckId++;
  state.fleet.push({ id, label: `Truck ${state.fleet.length + 1}`, capacity_kg: 5000, mileage_kmpl: 10 });
  renderFleet();
});

// ══════════════════════════════════════════════════════════════════════
// UI UPDATES
// ══════════════════════════════════════════════════════════════════════
function updateHeaderStats() {
  document.getElementById('nodeCount').textContent        = state.nodes.length;
  document.getElementById('fleetCount').textContent       = state.fleet.length;
  const totalDemand = state.nodes.filter(n => n.id !== state.depotId).reduce((s, n) => s + n.demand, 0);
  document.getElementById('totalDemandDisplay').textContent = totalDemand.toLocaleString();
}

function updateVariantBadge(variant) {
  const badge = document.getElementById('variantBadge');
  badge.textContent = variant;
  badge.style.color = variant === 'TD-VRPTW' ? '#a78bfa'
    : variant === 'VRPTW' ? '#60a5fa'
    : variant === 'mVRP'  ? '#4ade80'
    : '#f5a623';
}

function updateCostDisplay(solution, objective) {
  const el = document.getElementById('costDisplay');
  if (objective === 'fuel') {
    el.textContent = `⛽ ${solution.total_fuel.toFixed(2)} L`;
  } else {
    el.textContent = `⟷ ${solution.total_distance.toFixed(2)} km`;
  }
}

function setSolveLoading(loading) {
  document.getElementById('solveSpinner').classList.toggle('visible', loading);
  document.querySelector('.btn-solve-text').style.opacity = loading ? '0.5' : '1';
}

// ══════════════════════════════════════════════════════════════════════
// ROUTES PANEL
// ══════════════════════════════════════════════════════════════════════
function renderRoutesPanel(solution, objective, vehiclesMeta) {
  const container = document.getElementById('routesList');
  const empty     = document.getElementById('routesEmpty');
  container.innerHTML = '';

  const active = solution.routes.filter(r => r.node_ids.length > 2);
  if (!active.length) {
    container.style.display = 'none';
    empty.style.display = 'flex';
    return;
  }

  empty.style.display = 'none';
  container.style.display = 'flex';
  container.style.flexDirection = 'column';
  container.style.gap = '8px';

  // Solution summary card
  const summaryCard = document.createElement('div');
  summaryCard.className = 'solution-summary';
  const isFuel = objective === 'fuel';
  summaryCard.innerHTML = `
    <div class="summary-row">
      <span class="summary-label">Total distance</span>
      <span class="summary-value">${solution.total_distance.toFixed(2)} km</span>
    </div>
    <div class="summary-row">
      <span class="summary-label">Total fuel</span>
      <span class="summary-value ${isFuel ? 'highlight' : ''}">${solution.total_fuel.toFixed(2)} L</span>
    </div>
    <div class="summary-row">
      <span class="summary-label">Objective (${isFuel ? 'fuel' : 'distance'})</span>
      <span class="summary-value highlight">${solution.total_cost.toFixed(4)}</span>
    </div>
    <div class="summary-row">
      <span class="summary-label">Trucks used</span>
      <span class="summary-value">${active.length} / ${solution.routes.length}</span>
    </div>
  `;
  container.appendChild(summaryCard);

  // Per-route cards
  active.forEach(route => {
    const color   = ROUTE_COLORS[route.vehicle_id % ROUTE_COLORS.length];
    const vmeta   = vehiclesMeta.find(v => v.id === route.vehicle_id) || {};
    const capKg   = vmeta.capacity_kg  || Infinity;
    const mileage = vmeta.mileage_kmpl || 10;
    const label   = vmeta.label        || `Truck ${route.vehicle_id + 1}`;
    const loadPct = capKg < 1e8 ? Math.min(100, (route.total_load / capKg) * 100) : 0;
    const barColor = loadPct > 90 ? '#f87171' : loadPct > 70 ? '#f5a623' : '#4ade80';

    const card = document.createElement('div');
    card.className = 'route-card';

    const feasBadge = route.feasible
      ? `<span class="route-feasible ok">OK</span>`
      : `<span class="route-feasible bad">INFEASIBLE</span>`;

    const stopsHtml = route.node_ids.map(nid =>
      `<span class="stop-chip ${nid === 0 ? 'depot-chip' : ''}">${nid === 0 ? '⌂' : nid}</span>`
    ).join('');

    const fuelStr = (route.total_distance / mileage).toFixed(2);

    const capacityBar = capKg < 1e8 ? `
      <div class="capacity-bar-row">
        <div class="capacity-bar-labels">
          <span>Load</span>
          <span>${route.total_load.toFixed(0)} / ${capKg.toLocaleString()} kg (${loadPct.toFixed(0)}%)</span>
        </div>
        <div class="capacity-bar-track">
          <div class="capacity-bar-fill" style="width:${loadPct}%;background:${barColor}"></div>
        </div>
      </div>` : `<div class="route-stat"><span>Load</span><span>${route.total_load.toFixed(0)} kg</span></div>`;

    card.innerHTML = `
      <div class="route-card-header">
        <div class="route-color-dot" style="background:${color}"></div>
        <span class="route-label">${label}</span>
        ${feasBadge}
      </div>
      <div class="route-card-body">
        <div class="route-stat"><span>Distance</span><span>${route.total_distance.toFixed(2)} km</span></div>
        <div class="route-stat"><span>Fuel</span><span>${fuelStr} L @ ${mileage} km/L</span></div>
        ${route.total_time > 0 ? `<div class="route-stat"><span>Journey time</span><span>${route.total_time.toFixed(0)} min</span></div>` : ''}
        ${capacityBar}
        <div class="route-stops">${stopsHtml}</div>
        ${!route.feasible ? `<div class="infeasibility-msg">⚠ ${route.infeasibility_reason}</div>` : ''}
      </div>
    `;
    container.appendChild(card);
  });

  switchTab('routes');
}

// ══════════════════════════════════════════════════════════════════════
// SCHEDULE PANEL
// ══════════════════════════════════════════════════════════════════════
function renderSchedulePanel(solution) {
  const container = document.getElementById('scheduleList');
  const empty     = document.getElementById('scheduleEmpty');
  container.innerHTML = '';

  const withSched = solution.routes.filter(r => r.schedule && r.schedule.length > 1);
  if (!withSched.length) {
    container.style.display = 'none';
    empty.style.display = 'flex';
    return;
  }

  empty.style.display = 'none';
  container.style.display = 'flex';
  container.style.flexDirection = 'column';
  container.style.gap = '8px';

  withSched.forEach(route => {
    const color = ROUTE_COLORS[route.vehicle_id % ROUTE_COLORS.length];
    const vmeta = state.solutionVehicles.find(v => v.id === route.vehicle_id) || {};
    const div = document.createElement('div');
    div.className = 'schedule-vehicle';

    const stopsHtml = route.schedule.map(stop => {
      const isDepot = stop.node_id === 0;
      const waitStr = stop.wait_time > 0
        ? `<span class="tw-wait">wait ${stop.wait_time.toFixed(0)}m</span>` : '';
      return `
        <div class="schedule-stop">
          <div class="schedule-stop-node" style="color:${color}">${stop.node_id}</div>
          <div class="schedule-stop-body">
            <div class="schedule-stop-label">${isDepot ? '⌂ Depot' : `Node ${stop.node_id}`}</div>
            <div class="schedule-times">
              <span>arrive <b>${minsToTime(stop.arrival_time)}</b></span>
              ${waitStr}
              <span>depart <b>${minsToTime(stop.service_end)}</b></span>
              <span style="color:var(--text-dim)">${stop.cumulative_distance.toFixed(2)}km</span>
            </div>
          </div>
        </div>`;
    }).join('');

    div.innerHTML = `
      <div class="schedule-vehicle-header">
        <div class="route-color-dot" style="background:${color}"></div>
        ${vmeta.label || `Truck ${route.vehicle_id + 1}`}
        <span style="color:var(--text-dim);font-size:9px;margin-left:auto">${route.total_time.toFixed(0)} min</span>
      </div>
      ${stopsHtml}
    `;
    container.appendChild(div);
  });
}

// ══════════════════════════════════════════════════════════════════════
// NODES LIST
// ══════════════════════════════════════════════════════════════════════
function updateNodesList() {
  const container = document.getElementById('nodesList');
  const empty     = document.getElementById('nodesEmpty');

  if (!state.nodes.length) {
    container.style.display = 'none';
    empty.style.display = 'flex';
    return;
  }

  empty.style.display = 'none';
  container.style.display = 'flex';
  container.style.flexDirection = 'column';
  container.style.gap = '5px';
  container.innerHTML = '';

  state.nodes.forEach(node => {
    const isDepot = node.id === state.depotId;
    const row = document.createElement('div');
    row.className = 'node-row';
    row.innerHTML = `
      ${isDepot
        ? `<span class="node-depot-star">◎</span>`
        : `<div class="node-dot" style="background:#6b7499"></div>`}
      <span class="node-name">${node.label}</span>
      ${!isDepot && node.demand > 0 ? `<span class="node-demand-badge">${node.demand}kg</span>` : ''}
      ${node.hasTW ? `<span class="node-tw-badge">TW</span>` : ''}
    `;
    row.addEventListener('click', () => openEditModal(node.id));
    container.appendChild(row);
  });
}

// ══════════════════════════════════════════════════════════════════════
// NODE EDIT MODAL
// ══════════════════════════════════════════════════════════════════════
function openEditModal(nodeId) {
  const node = state.nodes.find(n => n.id === nodeId);
  if (!node) return;
  state.editingNodeId = nodeId;
  const isDepot = nodeId === state.depotId;

  document.getElementById('modalTitle').textContent       = `EDIT — ${node.label}`;
  document.getElementById('editLabel').value              = node.label;
  document.getElementById('editDemand').value             = node.demand;
  document.getElementById('editServiceTime').value        = node.serviceTime;
  document.getElementById('editEarliest').value           = minsToTime(node.earliest);
  document.getElementById('editLatest').value             = minsToTime(node.latest);
  document.getElementById('editHasTW').checked            = node.hasTW;
  document.getElementById('demandRow').style.display      = isDepot ? 'none' : 'flex';
  document.getElementById('modalBackdrop').classList.add('open');
}

function closeModal() {
  document.getElementById('modalBackdrop').classList.remove('open');
  state.editingNodeId = null;
}

function saveModal() {
  const node = state.nodes.find(n => n.id === state.editingNodeId);
  if (!node) return;
  node.label       = document.getElementById('editLabel').value || node.label;
  node.demand      = parseFloat(document.getElementById('editDemand').value)       || 0;
  node.serviceTime = parseFloat(document.getElementById('editServiceTime').value)  || 0;
  node.earliest    = timeToMins(document.getElementById('editEarliest').value);
  node.latest      = timeToMins(document.getElementById('editLatest').value);
  node.hasTW       = document.getElementById('editHasTW').checked;
  closeModal();
  render();
  updateNodesList();
  updateHeaderStats();
  showToast(`"${node.label}" updated`, 'success');
}

document.getElementById('modalClose').addEventListener('click', closeModal);
document.getElementById('modalCancel').addEventListener('click', closeModal);
document.getElementById('modalSave').addEventListener('click', saveModal);
document.getElementById('modalBackdrop').addEventListener('click', e => {
  if (e.target === e.currentTarget) closeModal();
});

// ══════════════════════════════════════════════════════════════════════
// MODE BUTTONS
// ══════════════════════════════════════════════════════════════════════
document.querySelectorAll('.mode-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.mode-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    state.mode = btn.dataset.mode;
    const hints = {
      add:    'Click canvas to add nodes · First node auto-set as depot',
      depot:  'Click a node to set it as depot',
      edit:   'Click a node to edit (demand, time window, label)',
      delete: 'Click a node to delete it'
    };
    document.getElementById('canvasHint').textContent = hints[state.mode] || '';
  });
});

// ══════════════════════════════════════════════════════════════════════
// HEADER BUTTONS
// ══════════════════════════════════════════════════════════════════════
document.getElementById('btnSolve').addEventListener('click', solve);

document.getElementById('btnClear').addEventListener('click', () => {
  state.nodes      = [];
  state.nextNodeId = 0;
  state.depotId    = null;
  state.solution   = null;
  document.getElementById('variantBadge').textContent = 'READY';
  document.getElementById('variantBadge').style.color = '';
  document.getElementById('costDisplay').textContent  = '—';
  document.getElementById('routesList').style.display   = 'none';
  document.getElementById('routesEmpty').style.display  = 'flex';
  document.getElementById('scheduleList').style.display  = 'none';
  document.getElementById('scheduleEmpty').style.display = 'flex';
  render();
  updateHeaderStats();
  updateNodesList();
  showToast('Canvas cleared', '');
});

document.getElementById('btnRandom').addEventListener('click', () => {
  state.nodes      = [];
  state.nextNodeId = 0;
  state.depotId    = null;
  state.solution   = null;

  const W = canvas.width, H = canvas.height;
  const margin = 70, count = 14;
  var avg = 500;

  for (let i = 0; i < count; i++) {
    if(avg < 300) avg = 400;
    const x = margin + Math.random() * (W - 2 * margin);
    const y = margin + Math.random() * (H - 2 * margin);
    const id = state.nextNodeId++;
    // Demand: 100–1000 kg for customers, 0 for depot
    const demand = id === 0 ? 0 : Math.round((Math.random() * 1000));
    avg = avg*i + demand;
    avg = avg/(i+1);
    state.nodes.push({
      id, x, y, demand,
      earliest: 480, latest: 1200, serviceTime: 10,
      label: id === 0 ? 'Depot' : `N${id}`,
      hasTW: false
    });
  }
  state.depotId = 0;
  render();
  updateHeaderStats();
  updateNodesList();
  showToast(`${count} random nodes generated (100–1000 kg demands)`, 'success');
});

// ══════════════════════════════════════════════════════════════════════
// WORKING HOURS
// ══════════════════════════════════════════════════════════════════════
document.getElementById('enableWorkHours').addEventListener('change', (e) => {
  document.getElementById('workHoursInputs').style.display = e.target.checked ? 'block' : 'none';
});

// ══════════════════════════════════════════════════════════════════════
// SPEED PROFILE
// ══════════════════════════════════════════════════════════════════════
document.getElementById('enableSpeedProfile').addEventListener('change', (e) => {
  document.getElementById('speedProfileArea').style.display = e.target.checked ? 'block' : 'none';
});

function renderSpeedSegments() {
  const list = document.getElementById('speedSegmentList');
  list.innerHTML = '';
  state.speedSegments.forEach((seg, i) => {
    const div = document.createElement('div');
    div.className = 'speed-segment';
    div.innerHTML = `
      <input type="time" value="${seg.start}" data-i="${i}" data-f="start" />
      <span class="speed-seg-label">→</span>
      <input type="time" value="${seg.end}"   data-i="${i}" data-f="end" />
      <span class="speed-seg-label">:</span>
      <input type="number" value="${seg.speed}" data-i="${i}" data-f="speed" style="width:38px" min="1" />
      <span class="speed-seg-label">km/h</span>
      <button class="speed-seg-del" data-i="${i}">✕</button>
    `;
    list.appendChild(div);
  });
  list.querySelectorAll('input').forEach(inp => {
    inp.addEventListener('change', e => {
      state.speedSegments[parseInt(e.target.dataset.i)][e.target.dataset.f] = e.target.value;
    });
  });
  list.querySelectorAll('.speed-seg-del').forEach(btn => {
    btn.addEventListener('click', e => {
      state.speedSegments.splice(parseInt(e.target.dataset.i), 1);
      renderSpeedSegments();
    });
  });
}

document.getElementById('addSpeedSegment').addEventListener('click', () => {
  state.speedSegments.push({ start: '09:00', end: '12:00', speed: 60 });
  renderSpeedSegments();
});

// ══════════════════════════════════════════════════════════════════════
// TABS
// ══════════════════════════════════════════════════════════════════════
function switchTab(name) {
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === name));
  document.querySelectorAll('.tab-content').forEach(c => c.classList.toggle('active', c.id === `tab-${name}`));
}
document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => switchTab(t.dataset.tab)));

// ══════════════════════════════════════════════════════════════════════
// TOAST
// ══════════════════════════════════════════════════════════════════════
let toastTimer = null;
function showToast(msg, type = '') {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className   = `toast show ${type === 'error' ? 'toast-error' : type === 'success' ? 'toast-success' : ''}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 3400);
}

// ══════════════════════════════════════════════════════════════════════
// TIME UTILITIES
// ══════════════════════════════════════════════════════════════════════
function timeToMins(t) {
  if (!t || !t.includes(':')) return 0;
  const [h, m] = t.split(':').map(Number);
  return h * 60 + m;
}
function minsToTime(m) {
  if (m >= 1e8) return '23:59';
  const h = Math.floor(m / 60) % 24;
  const min = Math.floor(m) % 60;
  return `${String(h).padStart(2,'0')}:${String(min).padStart(2,'0')}`;
}

// ══════════════════════════════════════════════════════════════════════
// INIT
// ══════════════════════════════════════════════════════════════════════
renderFleet();
renderSpeedSegments();
updateHeaderStats();
render();
