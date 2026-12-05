---
name: easyweather-project
display-name: EasyWeather Project
description: Use when modifying the EasyWeather app — the Tkinter desktop monolith (main.py) or the vanilla-JS web version (web/). Covers dual-version sync rules.
---

# EasyWeather Project

EasyWeather has **two versions of the same app** that are intentionally kept in sync. Any user-facing change (API fields, models, display formats, palette) usually must be applied to **both**.

## Versions
- **Desktop**: `main.py` — single-file Tkinter app (~980 lines). Transposed table where rows are parameters and columns are hours (up to 120 / 5 days). Dual-Treeview frozen first column, background fetch thread + queue, request-ID tagging (newest request wins), persistence in `city_history.json`.
- **Web**: `web/` — vanilla HTML/CSS/JS, zero dependencies, no build step. Same table on desktop (>768px, sticky first column), expandable card timeline on mobile (≤768px). Persistence in `localStorage` key `easyweather_state`, request cancellation via `AbortController`.

## Memory files are the source of truth
Before non-trivial changes, read `memory.md` (root) and `web/memory.md`. **After** changing behavior or usage contracts, update the relevant memory file(s) so both stay accurate.

## Sync rules — keep both versions identical
- **`HOURLY_FIELDS`**: defined once per version as the single source of truth for Open-Meteo hourly fields (`main.py` constant / `app.js` const). Changing fetched fields means updating it in both.
- **Models**: both versions must list the same models in the same order: Best Match, ECMWF IFS 0.25° (`ecmwf_ifs025`), ECMWF IFS HRES 9km (`ecmwf_ifs`), NOAA GFS Global (`gfs_global`), NCEP GFS Seamless (`ncep_gfs_seamless`), DWD ICON Seamless (`dwd_icon_seamless`).
- **Wind direction display**: Open-Meteo reports the "from" direction. Cardinal text and degrees show the raw "from" value; only the arrow glyph is inverted +180° (flow direction). Dir row format: `"{glyph} {cardinal} {degrees}°"` (e.g. `↘ NW 304°`). Desktop: `wind_cardinal`/`wind_arrow`; web: `windGlyph`/`fmtCompass`.
- **Color palette**: dark theme — BG `#000000`, CELL_BG `#333131`, HEADER_BG `#7c808b`, ACCENT `#8A8A8A` (web adds CELL_ALT `#292727`, GREY `#4B4B46`).
- **Behavior parity**: entry box updates to resolved location on success; model label updates only on success; history capped at 8 chips; default city Florianópolis; param rows in the same order.

## API
- Geocoding: `https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1` (param is `name=`, not `q=`)
- Forecast: `https://api.open-meteo.com/v1/forecast?...&forecast_days=5&timezone=auto` (timezone value is `auto`, not `local`)

## Deployment (`deploy.sh`)
Web app deploys to a Linux server via `deploy.sh` (repo root; run from Git Bash on Windows — no rsync, uses `tar` piped over SSH for a delete-aware sync).
- Modes: `./deploy.sh` (sync `web/` → `/var/www/html/ew`, `docker restart webserver`, health check), `--check` (SSH + container status), `--restart` (container only).
- Env overrides: `SSH_HOST` (default `easyweather` alias in `~/.ssh/config`), `REMOTE_DIR` (`/var/www/html/ew`), `CONTAINER` (`webserver`), `HEALTH_URL` (defaults to production `https://photos.hevdev.com/ew/`; curl-checked after restart).
- Production URL: https://photos.hevdev.com/ew/
- Prereqs: SSH key auth set up; the `webserver` container must bind-mount `/var/www/html/ew`.
- Keep this section and the `memory.md` Deployment section in sync if the procedure changes.

## Git workflow
Remote `origin` = https://github.com/herbertdeborba/EasyWeather.git, branch `main` tracks `origin/main`.
- **Session start**: run `git pull --ff-only` before making changes. If it fails due to local modifications, tell the user rather than stashing/rebasing unasked.
- **When the user asks to commit**: `git add` only the files relevant to the change (no blind `git add -A`), commit with a short imperative message in the style of existing history, then `git push` only when push was also requested.
- Never force-push, never revert uncommitted changes that weren't ours.

## Known pre-existing issue
`test_main.py` has 3 failing tests referencing a nonexistent `weekday_header` widget — unrelated to most changes; don't assume your edit caused them.