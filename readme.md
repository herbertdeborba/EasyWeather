# EasyWeather

EasyWeather is a simple, dependency-light hourly weather forecast viewer powered by the free [Open-Meteo API](https://open-meteo.com/). It shows up to **5 days (120 hours) of hourly data** in a transposed table — rows are parameters (wind, temperature, humidity, …) and columns are time periods.

The project ships **two versions of the same app**, intentionally kept in sync:

| Version | Code | Stack |
|---|---|---|
| Desktop | [`main.py`](main.py) | Single-file Tkinter app (standard library only) |
| Web | [`web/`](web/) | Vanilla HTML/CSS/JS, zero dependencies, no build step |

## Features

- **City search with geocoding** — type a city name and get the resolved location (name, region, country) back in the entry box on success.
- **6 forecast models**, selectable in the same order in both versions: Best Match, ECMWF IFS 0.25°, ECMWF IFS HRES 9 km, NOAA GFS Global, NCEP GFS Seamless, DWD ICON Seamless.
- **5-day hourly table** with the following parameter rows: time, weather, temperature, wind speed, wind direction, humidity, etc.
- **Wind direction display** — 16-point cardinal text and raw degrees show the meteorological "from" direction; the arrow glyph is inverted (+180°) to point where the wind blows toward (e.g. `↘ NW 304°`).
- **Search history** — up to 8 recent city chips (desktop: `city_history.json`, web: `localStorage` key `easyweather_state`).
- **Dark, sober theme** on desktop (black / grey palette); the web version mirrors the palette.
- **Responsive web layout** — transposed table with a frozen first column on desktop (> 768 px), expandable card timeline on mobile (≤ 768 px).
- **Robust fetching** — background fetch with request-ID tagging (newest request wins) on desktop, `AbortController` cancellation on web.

## Data source

- Geocoding: `https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1`
- Forecast: `https://api.open-meteo.com/v1/forecast?...&forecast_days=5&timezone=auto`

## Getting started

### Desktop

No third-party dependencies — just Python 3 with Tkinter (bundled with the official installers on Windows/macOS):

```bash
python main.py
```

### Web

No build step. Open [`web/index.html`](web/index.html) directly in a browser, or serve the folder:

```bash
cd web
python -m http.server 8000
# open http://localhost:8000
```

Production URL: https://photos.hevdev.com/ew/

## Project structure

```
EasyWeather/
├── main.py            # Single-file Tkinter desktop app
├── city_history.json  # Desktop app persistence (last search, history, model)
├── test_main.py       # Tests for main.py
├── deploy.sh          # Deploys the web app to the production server
├── memory.md          # Project memory / design notes (desktop)
└── web/
    ├── index.html     # Web app markup
    ├── app.js         # Web app logic (HOURLY_FIELDS, models, rendering)
    ├── style.css      # Web app styles
    └── memory.md      # Project memory / design notes (web)
```

## Deployment (web app)

[`deploy.sh`](deploy.sh) deploys `web/` to a Linux server over SSH (run from Git Bash on Windows — no rsync, it pipes `tar` over SSH for a delete-aware sync):

```bash
./deploy.sh            # sync web/ → server, restart container, health check
./deploy.sh --check    # SSH + container status
./deploy.sh --restart  # restart the container only
```

Configuration via environment variables: `SSH_HOST` (default `easyweather` alias in `~/.ssh/config`), `REMOTE_DIR` (default `/var/www/html/ew`), `CONTAINER` (default `webserver`), `HEALTH_URL` (default: the production URL).

## Keeping both versions in sync

User-facing changes (API fields, models, display formats, palette) must be applied to **both** versions. The single sources of truth are `HOURLY_FIELDS` in `main.py` and `web/app.js`, the shared model list, and the `memory.md` files, which document the behavior contracts in detail.