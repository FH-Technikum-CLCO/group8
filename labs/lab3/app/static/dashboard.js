// Campus EV Charger Dashboard — frontend
// Reads cards from GET /api/chargers and changes a status with
// POST /api/chargers/{id}/status  {"status": "Available" | "Charging" | "Faulted"}.
// The page never trusts its own state after a change: it always reloads from the API,
// so a second laptop that presses Refresh sees exactly what the first one sees.

"use strict";

const API_BASE = "/api/chargers";
const HISTORY_LIMIT = 5;

// Stable IDs from the shared design, in the order the cards are shown.
const CHARGER_ORDER = ["library", "engineering", "residence-hall"];
const FALLBACK_NAMES = {
  library: "Library",
  engineering: "Engineering",
  "residence-hall": "Residence Hall",
};

// Which buttons each status offers. Labels match the demo script.
const ACTIONS = {
  Available: [
    { label: "Start charging", status: "Charging", style: "btn" },
    { label: "Simulate fault", status: "Faulted", style: "btn btn-danger" },
  ],
  Charging: [
    { label: "End charging", status: "Available", style: "btn" },
    { label: "Simulate fault", status: "Faulted", style: "btn btn-danger" },
  ],
  Faulted: [
    { label: "Return to service", status: "Available", style: "btn btn-primary" },
  ],
};

const els = {
  grid: document.getElementById("chargers"),
  message: document.getElementById("message"),
  loadedAt: document.getElementById("loaded-at"),
  refresh: document.getElementById("refresh"),
  template: document.getElementById("card-template"),
};

// ---------- time helpers ----------

// The server sends UTC. If a timestamp arrives without a zone ("2026-12-08T11:00:00"),
// the browser would read it as local time, so treat it as UTC explicitly.
function parseUtc(value) {
  if (!value) return null;
  const text = String(value);
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/i.test(text);
  const date = new Date(hasZone ? text : `${text}Z`);
  return Number.isNaN(date.getTime()) ? null : date;
}

function formatTime(date) {
  if (!date) return "unknown time";
  const sameDay = date.toDateString() === new Date().toDateString();
  const time = date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  return sameDay ? time : `${date.toLocaleDateString()} ${time}`;
}

// ---------- data ----------

function normalizeEvent(raw) {
  return {
    from: raw.previous_status ?? null,
    to: raw.new_status,
    at: parseUtc(raw.timestamp),
    rawTimestamp: raw.timestamp,
  };
}

function normalizeCharger(raw) {
  const history = (Array.isArray(raw.history) ? raw.history : [])
    .map(normalizeEvent)
    .sort((a, b) => (b.at?.getTime() ?? 0) - (a.at?.getTime() ?? 0)); // newest first
  const newest = history[0];
  return {
    id: raw.id,
    location: raw.location || FALLBACK_NAMES[raw.id] || raw.id,
    // The newest event decides the status; use the API's field if present, else derive it.
    status: raw.status ?? newest?.to ?? "Unknown",
    lastUpdate: parseUtc(raw.last_update) ?? newest?.at ?? null,
    history,
  };
}

function sortChargers(list) {
  const rank = (id) => {
    const i = CHARGER_ORDER.indexOf(id);
    return i === -1 ? CHARGER_ORDER.length : i;
  };
  return [...list].sort((a, b) => rank(a.id) - rank(b.id) || a.id.localeCompare(b.id));
}

async function readError(response) {
  try {
    const body = await response.json();
    if (body && (body.error || body.message)) return body.error || body.message;
  } catch (_) { /* not JSON */ }
  return `${response.status} ${response.statusText}`.trim();
}

// One place for fetch + error handling, so every failure ends up as a readable sentence.
async function request(url, options, what) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (_) {
    // fetch only throws when no HTTP answer arrived at all (server down, no network).
    throw new Error(`${what}: the server could not be reached`);
  }
  if (!response.ok) throw new Error(`${what}: ${await readError(response)}`);
  return response;
}

async function fetchChargers() {
  const what = "Could not load chargers";
  const response = await request(API_BASE, {
    headers: { Accept: "application/json" },
    cache: "no-store", // never show a cached status on the second laptop
  }, what);
  let body;
  try {
    body = await response.json();
  } catch (_) {
    throw new Error(`${what}: the server did not send JSON`);
  }
  if (!Array.isArray(body)) throw new Error(`${what}: unexpected response from ${API_BASE}`);
  return sortChargers(body.map(normalizeCharger));
}

async function postStatus(id, status) {
  await request(`${API_BASE}/${encodeURIComponent(id)}/status`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ status }),
  }, `Could not set ${id} to ${status}`);
}

// ---------- rendering (textContent only, never innerHTML with API data) ----------

function showMessage(text) {
  els.message.textContent = text;
  els.message.hidden = false;
}

function clearMessage() {
  els.message.hidden = true;
  els.message.textContent = "";
}

function renderHistoryItem(event) {
  const li = document.createElement("li");
  const change = document.createElement("span");
  change.textContent = event.from ? `${event.from} → ${event.to}` : `Started as ${event.to}`;
  const time = document.createElement("time");
  if (event.at) time.dateTime = event.at.toISOString();
  time.title = event.at ? event.at.toISOString() : String(event.rawTimestamp ?? "");
  time.textContent = formatTime(event.at);
  li.append(change, time);
  return li;
}

function renderCard(charger) {
  const card = els.template.content.firstElementChild.cloneNode(true);
  card.dataset.id = charger.id;
  card.dataset.status = charger.status;

  card.querySelector(".card-title").textContent = charger.location;

  const badge = card.querySelector(".badge");
  badge.textContent = charger.status;
  badge.dataset.status = charger.status;

  card.querySelector(".last-update").textContent = `Last update: ${formatTime(charger.lastUpdate)}`;

  const actions = card.querySelector(".actions");
  for (const action of ACTIONS[charger.status] ?? []) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = action.style;
    button.textContent = action.label;
    button.dataset.action = action.status;
    button.addEventListener("click", () => changeStatus(card, charger.id, action.status));
    actions.append(button);
  }

  const history = card.querySelector(".history");
  const recent = charger.history.slice(0, HISTORY_LIMIT);
  if (recent.length === 0) {
    const li = document.createElement("li");
    li.textContent = "No history yet";
    history.append(li);
  } else {
    recent.forEach((event) => history.append(renderHistoryItem(event)));
  }
  return card;
}

function renderChargers(chargers) {
  els.grid.replaceChildren(...chargers.map(renderCard));
  if (chargers.length === 0) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "No chargers found.";
    els.grid.append(p);
  }
}

// ---------- actions ----------

// Returns true if the cards were redrawn, false if loading failed (the message says why).
async function loadOnce() {
  els.refresh.disabled = true;
  els.grid.setAttribute("aria-busy", "true");
  try {
    const chargers = await fetchChargers();
    renderChargers(chargers);
    clearMessage();
    els.loadedAt.textContent = `Updated ${formatTime(new Date())}`;
    return true;
  } catch (error) {
    showMessage(error.message);
    return false;
  } finally {
    els.refresh.disabled = false;
    els.grid.setAttribute("aria-busy", "false");
  }
}

// At most one reload (GET) runs at a time. If a reload is asked for while one is running,
// the running one may have read the data before the latest change, so exactly one more
// reload runs after it. Callers get a promise for the reload that includes their change.
let currentLoad = null;
let queuedLoad = null;

function loadAndRender() {
  if (currentLoad) {
    queuedLoad ??= currentLoad.then(() => {
      queuedLoad = null;
      return loadAndRender();
    });
    return queuedLoad;
  }
  currentLoad = loadOnce().finally(() => { currentLoad = null; });
  return currentLoad;
}

async function changeStatus(card, id, status) {
  const buttons = card.querySelectorAll(".actions button");
  buttons.forEach((b) => { b.disabled = true; });
  try {
    await postStatus(id, status);
  } catch (error) {
    showMessage(error.message);
    buttons.forEach((b) => { b.disabled = false; });
    return;
  }
  // The change is saved. Reload everything from the API (never trust local state).
  // If the reload fails, the old card stays: re-enable its buttons so the page isn't stuck.
  const redrawn = await loadAndRender();
  if (!redrawn) buttons.forEach((b) => { b.disabled = false; });
}

els.refresh.addEventListener("click", loadAndRender);
loadAndRender();
