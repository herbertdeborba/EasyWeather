/* ============================================================
   EasyWeather — Web Edition (app.js)
   ============================================================ */

// ---- Constants ----
const GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search";
const FORECAST_URL  = "https://api.open-meteo.com/v1/forecast";
const OPEN_METEO_URL = "https://open-meteo.com";
const HOURS_SHOW = 120;

// Single source of truth for Open-Meteo hourly fields requested and processed
const HOURLY_FIELDS = ["temperature_2m", "weather_code", "wind_speed_10m",
                       "wind_direction_10m", "wind_gusts_10m", "apparent_temperature",
                       "relative_humidity_2m", "precipitation", "cloud_cover",
                       "visibility", "surface_pressure"];

// Display label, data key (matches API field), unit suffix, type
const PARAMS = [
  ["⏱ Time",           "time",                "",    "time"],
  ["💨 Wind (km/h)",    "wind_speed_10m",       "km/h","number"],
  ["🌬 Gusts (km/h)",   "wind_gusts_10m",       "km/h","number"],
  ["🧭 Dir",           "wind_direction_10m",   "",    "compass"],
  ["🌡 Temp (°C)",      "temperature_2m",        "°C",  "number"],
  ["🥶 Feels (°C)",     "apparent_temperature",  "°C",  "number"],
  ["💧 Humidity (%)",   "relative_humidity_2m",  "%",   "number"],
  ["🌧 Precip (mm)",    "precipitation",         "mm",  "number"],
  ["☁️ Cloud (%)",      "cloud_cover",           "%",   "number"],
  ["👁 Vis (km)",       "visibility",            "km",  "number"],
  ["📊 Pressure (hPa)", "surface_pressure",      "hPa", "number"],
];

const AVAILABLE_MODELS = [
  ["best_match",        "Best Match"],
  ["ecmwf_ifs025",      "ECMWF IFS 0.25°"],
  ["ecmwf_ifs",         "ECMWF IFS HRES 9km"],
  ["gfs_global",        "NOAA GFS Global"],
  ["ncep_gfs_seamless", "NCEP GFS Seamless"],
  ["dwd_icon_seamless", "DWD ICON Seamless"],
];

// Same format as the desktop app's format_coordinates(): "27.5954° S, 48.5480° W"
function formatCoordinates(latitude, longitude) {
  const latDir = latitude >= 0 ? "N" : "S";
  const lonDir = longitude >= 0 ? "E" : "W";
  return `${Math.abs(latitude).toFixed(4)}\u00B0 ${latDir}, ${Math.abs(longitude).toFixed(4)}\u00B0 ${lonDir}`;
}

const DEFAULT_CITY = "Florianópolis";
const MAX_HISTORY = 8;

// ---- DOM refs ----
const cityInput    = document.getElementById("cityInput");
const searchBtn    = document.getElementById("searchBtn");
const modelSelect  = document.getElementById("modelSelect");
const historyBar   = document.getElementById("historyBar");
const loadingEl    = document.getElementById("loading");
const errorMsg     = document.getElementById("errorMsg");
const locationLbl  = document.getElementById("locationLabel");
const tableView    = document.getElementById("tableView");
const cardsView    = document.getElementById("cardsView");
const headerRow    = document.getElementById("headerRow");
const bodyRows     = document.getElementById("bodyRows");
const cardsList    = document.getElementById("cardsList");
const modalOverlay = document.getElementById("modalOverlay");
const modalContent = document.getElementById("modalBody");
const modalClose   = document.getElementById("modalClose");
const statusMsg    = document.getElementById("statusMsg");
const modelLink    = document.getElementById("modelLink");

// ---- State ----
let currentAbort = null;       // AbortController for cancelling stale requests
let forecastData = null;       // { location, hours, lat, lon }
let isMobile = window.innerWidth <= 768;

window.addEventListener("resize", () => {
  const wasMobile = isMobile;
  isMobile = window.innerWidth <= 768;
  if (wasMobile !== isMobile && forecastData) render();
});

// ============================================================
// Persistence (localStorage)
// ============================================================
function loadState() {
  try {
    return JSON.parse(localStorage.getItem("easyweather_state")) || {};
  } catch { return {}; }
}

function saveState(locationStr, history, modelKey) {
  localStorage.setItem("easyweather_state", JSON.stringify({
    lastSearch: locationStr, history, model: modelKey
  }));
}

// ============================================================
// Compass direction (16-point, same as desktop app)
// ============================================================
const COMPASS = ["N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW"];

// Parse an Open-Meteo local time string as a proper Date.
// API returns e.g. "2024-01-01T06:00" (no timezone). Replacing T with space
// ensures every browser treats it as local time rather than UTC.
function parseLocalTime(isoStr) {
  return new Date(isoStr.replace("T", " "));
}

function compassArrow(fromDeg) {
  // Map the raw "from" direction directly to its 16-point cardinal.
  // Each band is 22.5° wide, centered on multiples of 22.5° (N=0°).
  return COMPASS[Math.round(fromDeg / 22.5) % 16];
}

// Unicode arrow pointing to where the wind blows TOWARD (flow direction).
// Open-Meteo's wind_direction_10m is the "from" direction, so the glyph is
// inverted (+180°) — same rule as the desktop app's wind_arrow().
const ARROWS = ["↑","↗","→","↘","↓","↙","←","↖"];
function windGlyph(fromDeg) {
  return ARROWS[Math.round((((fromDeg + 180) % 360)) / 45) % 8];
}

// Arrow + cardinal + raw fetched degrees (e.g. "↘ NW 304°")
function fmtCompass(fromDeg) {
  return `${windGlyph(fromDeg)} ${compassArrow(fromDeg)} ${Math.round(fromDeg)}\u00B0`;
}

// Format a Date for column headers: "Mon 6/12 06:00"
function fmtHeader(d) {
  return new Intl.DateTimeFormat(undefined, {
    weekday: "short", day: "numeric", hour: "2-digit", minute: "2-digit"
  }).format(d);
}

// Format a Date for the time row in the table: full ISO-friendly display
function fmtTimeRow(isoStr) {
  const d = parseLocalTime(isoStr);
  return new Intl.DateTimeFormat(undefined, {
    weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"
  }).format(d);
}

// ============================================================
// API helpers
// ============================================================
async function geocode(city) {
  const params = new URLSearchParams({ name: city, count: "1" });
  const res = await fetch(`${GEOCODING_URL}?${params}`);
  if (!res.ok) throw new Error(`Geocoding failed (${res.status})`);
  const data = await res.json();
  if (!data.results?.length) throw new Error(`City "${city}" not found`);
  return data.results[0];
}

async function fetchForecast(lat, lon, modelKey) {
  const params = new URLSearchParams({
    latitude: lat, longitude: lon,
    hourly: HOURLY_FIELDS.join(","),
    forecast_days: 5,
    timezone: "auto",
  });
  if (modelKey && modelKey !== "best_match") {
    params.set("models", modelKey);
  }

  const res = await fetch(`${FORECAST_URL}?${params}`);
  if (!res.ok) throw new Error(`Forecast API failed (${res.status})`);
  return res.json();
}

// ============================================================
// Data transformation
// ============================================================
function transformData(raw, locationStr) {
  const h = raw.hourly;
  const timeSlice = h.time.slice(0, HOURS_SHOW);
  const numKeys = HOURLY_FIELDS;

  const hours = timeSlice.map((t, i) => {
    const row = { time: t };
    for (const key of numKeys) {
      row[key] = h[key]?.[i];
    }
    return row;
  });

  return { locationStr, hours };
}

// ============================================================
// Rendering — Table view (desktop)
// ============================================================
function renderTable() {
  if (!forecastData) return;
  const { locationStr, hours } = forecastData;

  // Build header row
  headerRow.innerHTML = "";
  const thParam = document.createElement("th");
  thParam.textContent = "";
  headerRow.appendChild(thParam);

  for (const h of hours) {
    const th = document.createElement("th");
    th.textContent = fmtHeader(parseLocalTime(h.time));
    headerRow.appendChild(th);
  }

  // Build body rows
  bodyRows.innerHTML = "";

  for (const [label, key, unit, type] of PARAMS) {
    const tr = document.createElement("tr");

    // Parameter label cell
    const tdLabel = document.createElement("td");
    tdLabel.textContent = label;
    tr.appendChild(tdLabel);

    // Data cells
    for (const h of hours) {
      const td = document.createElement("td");
      let val;
      if (type === "time") {
        val = fmtTimeRow(h.time);
      } else if (type === "compass") {
        val = h[key] != null ? fmtCompass(h[key]) : "";
      } else {
        const raw = h[key];
        val = raw != null ? (Number.isInteger(raw) ? raw : parseFloat(raw).toFixed(1)) : "—";
        if (unit && val !== "—") val += ` ${unit}`;
      }
      td.textContent = val;

      // Double-click for detail
      td.addEventListener("dblclick", () => showDetail(h, locationStr));
      tr.appendChild(td);
    }

    bodyRows.appendChild(tr);
  }
}

// ============================================================
// Rendering — Cards view (mobile)
// ============================================================
function renderCards() {
  if (!forecastData) return;
  const { hours } = forecastData;

  cardsList.innerHTML = "";

  for (const h of hours) {
    const card = document.createElement("div");
    card.className = "card";

    // Card header (time)
    const hdr = document.createElement("div");
    hdr.className = "card-header";
    hdr.textContent = fmtHeader(parseLocalTime(h.time));

    // Toggle expand/collapse
    hdr.addEventListener("click", () => card.classList.toggle("expanded"));

    const body = document.createElement("div");
    body.className = "card-body";

    for (const [label, key, unit, type] of PARAMS) {
      if (type === "time") continue; // skip time row in cards
      const row = document.createElement("div");
      row.className = "card-row";

      let val;
      if (type === "compass") {
        val = h[key] != null ? fmtCompass(h[key]) : "";
      } else {
        const raw = h[key];
        val = raw != null ? (Number.isInteger(raw) ? raw : parseFloat(raw).toFixed(1)) : "—";
        if (unit && val !== "—") val += ` ${unit}`;
      }

      row.innerHTML = `<span class="card-label">${label}</span><span class="card-value">${val}</span>`;
      body.appendChild(row);
    }

    card.appendChild(hdr);
    card.appendChild(body);
    cardsList.appendChild(card);
  }
}

// ============================================================
// Detail modal
// ============================================================
function showDetail(hour, locationStr) {
  const d = parseLocalTime(hour.time);
  let html = `<h3 style="margin-bottom:12px">${locationStr}</h3>`;
  html += `<p style="color:var(--light-grey);margin-bottom:16px">`;

  const fullFmt = new Intl.DateTimeFormat(undefined, {
    weekday: "long", year: "numeric", month: "long", day: "numeric", hour: "2-digit", minute: "2-digit"
  });
  html += fullFmt.format(d);
  html += `</p>`;

  for (const [label, key, unit, type] of PARAMS) {
    let val;
    if (type === "time") continue;
    else if (type === "compass") {
      val = hour[key] != null ? fmtCompass(hour[key]) : "";
    } else {
      const raw = hour[key];
      val = raw != null ? (Number.isInteger(raw) ? raw : parseFloat(raw).toFixed(1)) : "—";
      if (unit && val !== "—") val += ` ${unit}`;
    }
    html += `<div class="detail-row"><span class="detail-label">${label}</span><span class="detail-value">${val}</span></div>`;
  }

  modalContent.innerHTML = html;
  modalOverlay.style.display = "flex";
}

modalClose.addEventListener("click", () => { modalOverlay.style.display = "none"; });
modalOverlay.addEventListener("click", (e) => { if (e.target === modalOverlay) modalOverlay.style.display = "none"; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") modalOverlay.style.display = "none"; });

// ============================================================
// History chips
// ============================================================
function renderHistory(history) {
  const hist = history || [];
  historyBar.innerHTML = "";
  for (const loc of hist) {
    const chip = document.createElement("span");
    chip.className = "history-chip";
    chip.textContent = loc;
    // Search by the full location string, not the short city name: short names
    // are ambiguous and the geocoder (count=1) can resolve them to a different
    // city with the same name, creating duplicate history chips.
    chip.addEventListener("click", () => doSearch(loc));
    historyBar.appendChild(chip);
  }
  if (hist.length > 0) {
    const clearBtn = document.createElement("button");
    clearBtn.className = "history-clear";
    clearBtn.textContent = "Clear";
    clearBtn.addEventListener("click", () => {
      const s = loadState();
      saveState(s.lastSearch, [], s.model);
      renderHistory([]);
    });
    historyBar.appendChild(clearBtn);
  }
}

// ============================================================
// Master search orchestrator
// ============================================================
async function doSearch(cityName) {
  // Cancel any in-flight request
  if (currentAbort) currentAbort.abort();
  currentAbort = new AbortController();
  const signal = currentAbort.signal;

  const modelKey = modelSelect.value;
  cityInput.value = cityName || DEFAULT_CITY;
  searchBtn.disabled = true;
  loadingEl.style.display = "block";
  errorMsg.style.display = "none";
  statusMsg.textContent = `Searching "${cityName}"…`;

  try {
    const geo = await geocode(cityName);
    if (signal.aborted) return;

    const raw = await fetchForecast(geo.latitude, geo.longitude, modelKey);
    if (signal.aborted) return;

    const locationStr = [geo.name, geo.admin1, geo.country].filter(Boolean).join(", ");
    const data = transformData(raw, locationStr);
    forecastData = data;

    // Update state
    locationLbl.textContent = data.locationStr;
    cityInput.value = data.locationStr;

    const saved = loadState();
    const prevHistory = saved.history || [];
    const hist = [data.locationStr, ...prevHistory.filter(c => c.toLowerCase() !== data.locationStr.toLowerCase())].slice(0, MAX_HISTORY);
    saveState(data.locationStr, hist, modelKey);
    renderHistory(hist);

    // Update model link in status bar
    const modelName = AVAILABLE_MODELS.find(m => m[0] === modelKey)?.[1] || "Best Match";
    modelLink.textContent = `Powered by Open-Meteo (${modelName})`;
    modelLink.href = OPEN_METEO_URL;

    statusMsg.textContent = `${HOURS_SHOW} hours loaded. ${data.locationStr} (${formatCoordinates(geo.latitude, geo.longitude)})`;
    loadingEl.style.display = "none";
    render();

  } catch (err) {
    if (signal.aborted) return;
    errorMsg.textContent = err.message || "Something went wrong.";
    errorMsg.style.display = "block";
    statusMsg.textContent = "Error";
    loadingEl.style.display = "none";
  } finally {
    searchBtn.disabled = false;
  }
}

// ============================================================
// Render dispatcher (table vs cards)
// ============================================================
function render() {
  if (!forecastData) return;
  tableView.style.display = isMobile ? "none" : "";
  cardsView.style.display = isMobile ? "" : "none";
  if (isMobile) renderCards();
  else renderTable();
}

// ============================================================
// Event wiring
// ============================================================
searchBtn.addEventListener("click", () => doSearch(cityInput.value.trim()));
cityInput.addEventListener("keydown", (e) => { if (e.key === "Enter") doSearch(cityInput.value.trim()); });

// Startup: load last state
(function init() {
  const saved = loadState();
  if (saved.model) modelSelect.value = saved.model;
  if (saved.history?.length) renderHistory(saved.history);
  // Search by the full location string (old state may still carry a short cityName)
  const searchCity = saved.lastSearch || saved.cityName;
  if (searchCity) {
    cityInput.value = searchCity;
    doSearch(searchCity);
  } else {
    doSearch(DEFAULT_CITY);
  }
})();
