# EasyWeather Web — Project Memory

## Overview
Vanilla HTML/CSS/JS web version of the EasyWeather desktop app. Fetches hourly forecast data from the Open-Meteo API and displays it in a transposed table (rows = parameters, columns = time periods) on desktop, switching to expandable card timeline on mobile.

## Files
- `index.html` — page structure, no inline JS/CSS
- `style.css` — dark theme CSS, responsive at 768px breakpoint (~250 lines)
- `app.js` — all application logic (~416 lines)

## Architecture
Single-page app with zero dependencies. No build step, no frameworks. Runs both via `file://` and when served over HTTP.

### File separation
- **HTML** defines the DOM skeleton with semantic sections (`header`, `section`, `main`, `footer`)
- **CSS** uses CSS custom properties for theming, media queries for responsive layout
- **JS** is loaded at the bottom of `<body>`, runs immediately on page load (no IIFE wrapper needed — DOM elements are already available)

## Data Layer

### API endpoints
- **Geocoding**: `https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1`
  - Uses `name=` parameter (not `q=`)
  - Returns array of results with `name`, `admin1`, `country`, `latitude`, `longitude`
- **Forecast**: `https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&hourly=...&forecast_days=5&timezone=auto`
  - Timezone parameter is `auto` (not `local`)
  - Returns up to 120 hourly data points across all fields

### API field names (must match exactly)
Defined once as the `HOURLY_FIELDS` constant in `app.js` (single source of truth):
`fetchForecast` builds the `hourly=` query string via `HOURLY_FIELDS.join(",")`,
and `transformData` iterates the same array for numeric keys.
```
temperature_2m, weather_code, wind_speed_10m, wind_direction_10m,
wind_gusts_10m, apparent_temperature, relative_humidity_2m,
precipitation, cloud_cover, visibility, surface_pressure
```

### Models
5 selectable models via `models` query parameter:
- `best_match` (default, no param needed)
- `ecmwf_ifs025` — ECMWF IFS 0.25°
- `ecmwf_ifs` — ECMWF IFS HRES 9km
- `gfs_global` — NOAA GFS Global
- `ncep_gfs_seamless` — NCEP GFS Seamless
- `dwd_icon_seamless` — DWD ICON Seamless

### PARAMS array (display order)
Each entry is `[label, dataKey, unitSuffix, type]`:
```js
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
```

## Persistence
Uses `localStorage` key `"easyweather_state"` to persist between sessions:
- `lastSearch` — full resolved location string (e.g., "Florianópolis, Santa Catarina, Brazil")
- `history` — array of up to 8 recent location strings
- `model` — selected model key

State is saved after every successful search. On startup, the app restores the last city and automatically performs a search.

**Note (fixed 2026-12):** the short `cityName` field was removed. All searches (history chips, startup restore) use the full location string, matching the desktop app (`main.py` stores `last_city = loc_str`). Searching by short name is ambiguous — the geocoder (`count=1`) can resolve it to a different city with the same name, which created duplicate history chips. History dedupe is case-insensitive (`toLowerCase`), same as desktop. Old saved state with a stale `cityName` is handled via fallback (`saved.lastSearch || saved.cityName`).

## Request Cancellation
Uses `AbortController` to cancel stale requests:
- `currentAbort` holds the active controller
- Each new search aborts any in-flight request via `.abort()`
- API checks `if (signal.aborted) return;` after each await

## Rendering Architecture

### Desktop (>768px) — Transposed Table
- Uses a `<table>` with frozen first column via CSS `position: sticky`
- Header row shows abbreviated time labels (e.g., "Mon 6/12 06:00")
- Body rows show parameter values for each hour
- First column is sticky (`left: 0`) and remains visible during horizontal scroll
- Alternating column colors via `tbody td:nth-child(even)`
- Row hover highlights entire row with accent color on first column

### Mobile (≤768px) — Card Timeline
- Each hour becomes an expandable card in a vertical timeline
- Card header shows the time label; clicking expands/collapses
- Card body shows all parameter values as label-value pairs
- Cards are stacked vertically, scrollable within their container

### Responsive switching
- `isMobile` flag tracks current viewport width
- Window resize listener re-renders when crossing 768px breakpoint
- CSS media queries hide/show the appropriate view containers

## Detail Modal
Double-clicking any data cell (desktop) opens a modal overlay showing:
- Location string and full formatted datetime
- All parameter values for that hour in a clean label-value layout
- Closed via close button, clicking outside, or pressing Escape key

## Compass Direction
16-point compass (N, NNE, NE, ENE, E, ESE, SE, SSE, S, SSW, SW, WSW, W, WNW, NW, NNW) at 22.5° intervals. Open-Meteo reports the "from" direction in degrees; the cardinal label maps that raw value directly (`Math.round(deg/22.5) % 16`) with no inversion. `windGlyph(deg)` returns an 8-point unicode arrow (ARROWS constant) **inverted +180°** so it points to where the wind blows TOWARD (`ARROWS[Math.round(((deg+180)%360)/45) % 8]`) — same rule as the desktop app's `wind_arrow`. The Dir row format via `fmtCompass` is `"{glyph} {cardinal} {degrees}°"` (e.g. "↘ NW 304°"), used by table, cards, and detail modal.

## Color Palette
Dark/sober theme matching the desktop app:
- BG = `#000000`
- CELL_BG = `#333131`
- CELL_ALT = `#292727` (alternating columns)
- GREY = `#4B4B46` (borders, dividers)
- HEADER_BG = `#7c808b` (table headers, card headers)
- ACCENT = `#8A8A8A` (hover highlights, focus borders)
- LIGHT_GREY = `#a0a0a0` (secondary text)
- WHITE = `#ffffff` (primary text)

## Key Behaviors
- Entry box is updated on success with the full location string built as `name, admin1, country` (e.g. "Florianópolis, Santa Catarina, Brazil"), matching the desktop app
- Model label in status bar updates only on success
- Status message shows hours loaded, full location string, and coordinates, e.g. `120 hours loaded. Florianópolis, Santa Catarina, Brazil (27.5967° S, 48.5492° W)` (`formatCoordinates` mirrors desktop format)
- Startup automatically searches for the last city or defaults to "Florianópolis"
- History chips are clickable and trigger a new search with that city
- Clear history button resets the history array but preserves current city/model

## Current State (as of 2026-12-05)
- All API calls working correctly with proper parameter names (`name=`, `timezone=auto`)
- Geocoding and forecast endpoints tested and verified
- Responsive layout switches at 768px breakpoint
- localStorage persistence working for city, history, and model selection
- Defensive defaults added for `.filter()` calls on potentially undefined history arrays
- 2026-12-05: Dir rows now include an inverted unicode arrow glyph (flow direction), matching the desktop app: `windGlyph()` + updated `fmtCompass`.
- No known bugs or pending tasks