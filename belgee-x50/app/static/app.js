const $ = (id) => document.getElementById(id);
const titles = {
  overview: "Обзор", fuel: "Заправки", trips: "Траектории", devices: "Устройства",
};
let trajectoryMap, trajectoryLayer, selectedTrajectory;
let trajectoryItems = [];

for (const button of document.querySelectorAll("#nav button")) {
  button.addEventListener("click", () => {
    document.querySelector("#nav .active")?.classList.remove("active");
    document.querySelector(".page.active")?.classList.remove("active");
    button.classList.add("active");
    $(button.dataset.page).classList.add("active");
    $("page-title").textContent = titles[button.dataset.page];
    if (button.dataset.page === "trips" && trajectoryMap) setTimeout(() => trajectoryMap.invalidateSize(), 0);
  });
}

const fmt = (value, digits = 0) =>
  value === null || value === undefined ? "—" :
  Number(value).toLocaleString("ru-RU", { maximumFractionDigits: digits });
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, char => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[char]));
const dayLabel = (value) => new Date(`${value}T12:00:00`).toLocaleDateString("ru-RU");

function onlineValue(value) {
  if (value === true || value === "on") return true;
  if (value === false || value === "off" || value === "unavailable") return false;
  return null;
}

function render(data) {
  const vehicle = data.vehicle || {};
  const navigation = data.navigation || {};
  $("speed").textContent = fmt(vehicle.speed_kmh);
  $("odometer").textContent = fmt(vehicle.odometer_km, 1);
  $("range").textContent = fmt(vehicle.range_km);
  $("ignition").textContent = onlineValue(vehicle.ignition) === true ? "Включено" : onlineValue(vehicle.ignition) === false ? "Выключено" : vehicle.ignition ?? "—";
  $("fake-gps").textContent =
    onlineValue(navigation.fake_gps) === true ? "ВКЛ" :
    onlineValue(navigation.fake_gps) === false ? "ВЫКЛ" : "—";
  const progress = navigation.route_progress_m;
  const length = navigation.route_length_m;
  $("route-progress").textContent = progress == null ? "—" :
    `${fmt(progress / 1000, 1)} / ${fmt((length || 0) / 1000, 1)} км`;
  $("position").textContent =
    vehicle.latitude == null ? "—" :
    `${Number(vehicle.latitude).toFixed(4)}, ${Number(vehicle.longitude).toFixed(4)}`;

  const connection = $("connection");
  connection.className = `connection ${data.available ? "online" : "offline"}`;
  connection.innerHTML = `<span></span>${data.available ? "Данные HA доступны" : "Нет текущих данных"}`;
  $("last-updated").textContent = data.last_updated
    ? `Данные от ${new Date(data.last_updated).toLocaleString("ru-RU")}`
    : (data.error || "Нет данных");

  const names = {
    home_assistant: "Home Assistant", gateway: "X50 Gateway",
    relay: "X50 Relay", navigation: "X50 Navigation",
  };
  const components = data.components || {};
  $("component-list").innerHTML = Object.entries(names).map(([key, name]) => {
    const component = components[key] || {};
    const online = onlineValue(component.online);
    return `<div class="component">
      <span class="status-dot ${online === true ? "ok" : online === false ? "bad" : ""}"></span>
      <div><b>${name}</b><small>${esc(component.version || (online === true ? "доступен" : online === false ? "нет связи" : "нет данных"))}</small></div>
    </div>`;
  }).join("");
  $("device-details").innerHTML = `
    <dl>
      <div><dt>Состояние HA API</dt><dd>${esc(data.error || "Подключено")}</dd></div>
      <div><dt>Получено сущностей HA</dt><dd>${data.entity_count ?? 0}</dd></div>
      <div><dt>Автомобиль</dt><dd>Только чтение</dd></div>
      <div><dt>Датчик одометра</dt><dd>${esc(vehicle.odometer_entity_id || "Не найден")}</dd></div>
    </dl>`;
  trajectoryItems = data.trajectories || [];
  renderTrajectoryList(trajectoryItems);
}

function api(path) { return `${location.pathname.replace(/\/?$/, "/")}${path.replace(/^\//, "")}`; }
function renderTrajectoryList(items) {
  const list = $("trajectory-list");
  if (!list) return;
  if (!items.length) { list.innerHTML = '<p class="muted">Нет сохранённых траекторий</p>'; return; }
  list.innerHTML = items.map((item) => `<button data-trajectory="${esc(item.id)}" class="${item.id === selectedTrajectory ? "active" : ""}"><b>${new Date(item.started_at_ms || item.observed_at_ms || 0).toLocaleString("ru-RU")}</b><small>${fmt(item.distance_m, 1)} м · ${fmt(item.point_count || 0)} точек · ${fmt(item.segment_count || 1)} фрагм.</small></button>`).join("");
  list.querySelectorAll("button").forEach((button) => button.onclick = () => loadTrajectory(button.dataset.trajectory));
}
async function loadTrajectory(id) {
  const response = await fetch(api(`/api/trajectories/${encodeURIComponent(id)}`));
  if (!response.ok) return;
  selectedTrajectory = id; drawTrajectory(await response.json()); renderTrajectoryList(trajectoryItems);
}
function ensureTrajectoryMap() {
  if (trajectoryMap || !window.L) return;
  trajectoryMap = L.map("trajectory-map");
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(trajectoryMap);
  trajectoryLayer = L.layerGroup().addTo(trajectoryMap); trajectoryMap.setView([55.75, 37.62], 10);
}
function drawTrajectory(payload) {
  ensureTrajectoryMap(); if (!trajectoryMap) return;
  trajectoryLayer.clearLayers();
  const trajectory = payload.trajectory || {}, anchor = trajectory.anchor || {};
  if (!anchor.has_anchor || !Number.isFinite(Number(anchor.start_latitude)) || !Number.isFinite(Number(anchor.start_longitude))) {
    $("trajectory-note").textContent = "У этой поездки нет GPS/маршрутной привязки: сохранены только относительные точки."; return;
  }
  const lat0 = Number(anchor.start_latitude), lon0 = Number(anchor.start_longitude), bearing = Number(anchor.start_bearing_deg) * Math.PI / 180;
  const segments = new Map();
  for (const point of trajectory.points || []) {
    const x = Number(point.x_m), y = Number(point.y_m); if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    const east = x * Math.cos(bearing) - y * Math.sin(bearing), north = x * Math.sin(bearing) + y * Math.cos(bearing);
    const lat = lat0 + north / 111320, lon = lon0 + east / (111320 * Math.cos(lat0 * Math.PI / 180));
    const segment = Number.isFinite(Number(point.segment_id)) ? Number(point.segment_id) : 0;
    if (!segments.has(segment)) segments.set(segment, []); segments.get(segment).push([lat, lon]);
  }
  const bounds = [];
  for (const points of segments.values()) { if (!points.length) continue; L.polyline(points, { color:"#d946ef", weight:5, opacity:.94, lineCap:"round" }).addTo(trajectoryLayer); bounds.push(...points); }
  if (bounds.length) trajectoryMap.fitBounds(bounds, { padding:[24,24], maxZoom:17 });
  $("trajectory-note").textContent = `Точек: ${trajectory.points?.length || 0}; фрагментов: ${segments.size}. Между фрагментами линия намеренно не проводится.`;
}

function connect() {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(`${protocol}//${location.host}${location.pathname.replace(/\/?$/, "/")}api/ws`);
  socket.onmessage = (event) => render(JSON.parse(event.data));
  socket.onclose = () => {
    $("connection").className = "connection offline";
    $("connection").innerHTML = "<span></span>Переподключение…";
    setTimeout(connect, 2500);
  };
}

let mileageRequest = 0;
async function loadMileage() {
  const request = ++mileageRequest;
  $("mileage-note").textContent = "Загрузка истории…";
  $("period-mileage").textContent = "—";
  $("mileage-chart").replaceChildren();
  $("mileage-table").replaceChildren();
  try {
    const response = await fetch(api(`api/mileage?days=${$("mileage-period").value}`));
    const data = await response.json();
    if (request !== mileageRequest) return;
    if (!response.ok || data.error) throw new Error(data.error || "Не удалось загрузить историю");
    $("period-mileage").textContent = fmt(data.distance_km, 1);
    const notes = [data.covered_from ? `Доступные показания с ${new Date(data.covered_from).toLocaleString("ru-RU")}. Часовой пояс: ${data.timezone}.` : "Нет сохранённых показаний одометра за этот период."];
    notes.push("История ограничена сроком хранения HA. Пропуски обозначены прочерком.");
    if (data.cross_day_changes) notes.push("* Изменение между днями отнесено к дню получения показания; точное распределение неизвестно.");
    if (data.resets) notes.push("Уменьшения одометра исключены из расчёта.");
    $("mileage-note").textContent = notes.join(" ");
    const max = Math.max(1, ...data.days.map(day => day.distance_km || 0));
    $("mileage-chart").innerHTML = data.days.map(day => `<div class="bar-column" title="${esc(dayLabel(day.date))}: ${fmt(day.distance_km, 1)} км${day.estimated ? " (дата получения)" : ""}"><div class="bar ${day.distance_km == null ? "missing" : ""}" style="height:${day.distance_km == null ? 3 : Math.max(3, day.distance_km / max * 100)}%"></div><small>${day.date.slice(8)}</small></div>`).join("");
    $("mileage-table").innerHTML = `<table><thead><tr><th>Дата</th><th>Пробег, км</th></tr></thead><tbody>${data.days.slice().reverse().map(day => `<tr><td>${dayLabel(day.date)}</td><td>${fmt(day.distance_km, 1)}${day.estimated ? " *" : ""}</td></tr>`).join("")}</tbody></table>`;
  } catch (error) {
    if (request === mileageRequest) $("mileage-note").textContent = error.message;
  }
}
$("mileage-period").addEventListener("change", loadMileage);
$("open-fuel").addEventListener("click", () => document.querySelector('[data-page="fuel"]').click());

let fuelRecords = [], editingFuel = null;
function resetFuelForm() {
  editingFuel = null;
  $("fuel-form").reset();
  const today = new Date();
  $("fuel-date").value = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  $("fuel-form-title").textContent = "Добавить заправку";
  $("cancel-edit").hidden = true;
}
const costLabel = (costs) => Object.entries(costs).map(([currency, cost]) => `${fmt(cost, 2)} ${currency}`).join(" · ") || "—";
async function loadFuel() {
  const response = await fetch(api("api/fuel"));
  if (!response.ok) throw new Error("Не удалось загрузить журнал заправок");
  const {records, summary} = await response.json();
  fuelRecords = records;
  $("fuel-average").textContent = fmt(summary.l_per_100km, 1);
  $("fuel-costs").textContent = costLabel(summary.costs);
  $("fuel-summary").textContent = `${summary.count} заправок · ${fmt(summary.liters, 1)} л · ${costLabel(summary.costs)}`;
  $("fuel-overview-note").textContent = summary.intervals.length ? `Расход рассчитан на ${fmt(summary.distance_km, 1)} км между полными баками. В журнале ${summary.count} заправок.` : "Для расчёта расхода добавьте две заправки до полного бака и все доливы между ними.";
  $("fuel-list").innerHTML = records.length ? `<table><thead><tr><th>Дата</th><th>Одометр, км</th><th>Литры</th><th>Стоимость</th><th>Бак / примечание</th><th>Действия</th></tr></thead><tbody>${records.map(record => `<tr><td>${dayLabel(record.date)}</td><td>${fmt(record.odometer_km, 1)}</td><td>${fmt(record.liters, 2)}</td><td>${record.cost == null ? "—" : `${fmt(record.cost, 2)} ${esc(record.currency)}`}</td><td>${record.full_tank ? "Полный" : "Долив"}<small>${esc(record.note)}</small></td><td class="row-actions"><button data-edit="${esc(record.id)}">Изменить</button><button data-delete="${esc(record.id)}">Удалить</button></td></tr>`).join("")}</tbody></table>` : '<p class="muted">Заправок пока нет. Можно начать с прошлых чеков — записи сортируются по дате и одометру.</p>';
  $("fuel-intervals").innerHTML = summary.intervals.length ? `<table><thead><tr><th>Период</th><th>Пробег, км</th><th>Литры</th><th>л/100 км</th></tr></thead><tbody>${summary.intervals.slice().reverse().map(row => `<tr><td>${dayLabel(row.from)} — ${dayLabel(row.to)}</td><td>${fmt(row.distance_km, 1)}</td><td>${fmt(row.liters, 2)}</td><td>${fmt(row.l_per_100km, 2)}</td></tr>`).join("")}</tbody></table>` : '<p class="muted">Ещё нет завершённых интервалов между полными баками.</p>';
}
$("fuel-list").addEventListener("click", async event => {
  const button = event.target.closest("button");
  if (!button) return;
  const record = fuelRecords.find(item => item.id === (button.dataset.edit || button.dataset.delete));
  if (!record) return;
  if (button.dataset.edit) {
    editingFuel = record.id;
    for (const [key, value] of Object.entries(record)) {
      const field = $("fuel-form").elements.namedItem(key);
      if (!field) continue;
      if (field.type === "checkbox") field.checked = value;
      else field.value = value ?? "";
    }
    $("fuel-form-title").textContent = "Изменить заправку";
    $("cancel-edit").hidden = false;
    $("fuel-message").textContent = "";
    $("fuel-form").scrollIntoView({behavior: "smooth"});
  } else if (confirm(`Удалить заправку ${dayLabel(record.date)}, ${fmt(record.liters, 2)} л, одометр ${fmt(record.odometer_km, 1)} км?`)) {
    button.disabled = true;
    try {
      const response = await fetch(api(`api/fuel/${encodeURIComponent(record.id)}`), {method: "DELETE"});
      if (!response.ok) throw new Error("Не удалось удалить заправку");
      if (editingFuel === record.id) resetFuelForm();
      await loadFuel();
    } catch (error) { $("fuel-message").textContent = error.message; button.disabled = false; }
  }
});
$("cancel-edit").addEventListener("click", resetFuelForm);
$("fuel-form").addEventListener("submit", async event => {
  event.preventDefault();
  const payload = Object.fromEntries(new FormData(event.target));
  payload.full_tank = event.target.elements.full_tank.checked;
  const button = event.target.querySelector('[type="submit"]');
  button.disabled = true;
  $("fuel-message").textContent = "Сохранение…";
  try {
    const response = await fetch(api(`api/fuel${editingFuel ? `/${encodeURIComponent(editingFuel)}` : ""}`), {method: editingFuel ? "PUT" : "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Не удалось сохранить запись");
    resetFuelForm();
    $("fuel-message").textContent = "Заправка сохранена";
    await loadFuel();
  } catch (error) { $("fuel-message").textContent = error.message; }
  finally { button.disabled = false; }
});
resetFuelForm();
loadFuel().catch(error => { $("fuel-summary").textContent = error.message; });
loadMileage();
setInterval(loadMileage, 60000);
connect();
