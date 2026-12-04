# EasyWeather — Project Memory

## Overview
Single-file Tkinter desktop weather app (`main.py`, ~980 lines) that fetches hourly forecast data from the Open-Meteo API and displays it in a transposed table where **rows are parameters** (wind, temp, humidity, etc.) and **columns are time periods** (up to 120 hours / 5 days).

## File
- `C:\Users\herbe\OneDrive\Dev\EasyWeather\main.py` — everything is in this single file

## Data Layer
- **`fetch_forecast(city, model)`** — geocodes the city name, then fetches 5 days of hourly data. Returns `(location_string, hours_list, (lat, lon))` or raises.
- **`_json_get(url)`** — simple urllib-based JSON GET with 15s timeout.
- **Models** — 5 selectable models: Best Match, ECMWF IFS 0.25°, ECMWF IFS HRES 9km, NOAA GFS, DWD ICON Seamless.

## Persistence
- `city_history.json` — stored relative to `__file__`. Saves: `last_search` (resolved city name), history list (up to 8), and model key.
- `self.last_city` is initialized from `load_last_searched()` and only updated on successful fetch.

## Background Fetch
- **`do_search()`** — bumps `self._request_id`, disables search button, starts a daemon thread, activates poller.
- **`_fetch_worker(req_id, city, model_key)`** — runs `fetch_forecast` in try/except, puts `(req_id, result)` or `(req_id, exception)` on `queue.Queue`.
- **`_poll_queue()`** — drains the queue every 100ms via `root.after`.
- **`_deliver_result(req_id, payload)`** — discards stale results (req_id mismatch), stops poller on current result, updates UI or shows error dialogs.
- Newest request wins — older results arriving late are discarded by the request ID tag.

## UI Layout (top to bottom)
1. **Header** — app title, location label, search row (entry + Search button + Model combobox)
2. **History bar** — clickable chips of recent cities + "Clear" button
3. **Table area** — dual Treeview with Canvas overlays (frozen column + scrollable time columns)
4. **Status bar** — status message + clickable Open-Meteo link with model name

## Table Architecture (Dual-Tree Frozen Column)
The results table uses **two side-by-side Treeviews** to implement a frozen first column:

### Left tree (`self.tree`) — Frozen parameter column
- Contains only the `"param"` column (e.g., "⏱ Time", "💨 Wind (km/h)")
- No horizontal scroll. Fixed in place.
- Column config: `width=140, minwidth=110, anchor="w", stretch=False`
- Canvas overlay: `self.left_results`

### Right tree (`self.right_tree`) — Scrollable time columns
- Contains all time columns (`t0`, `t1`, …)
- Horizontally scrollable via horizontal scrollbar.
- Vertically scrollable; vertical scroll is synced to left tree.
- Canvas overlay: `self.results`

### Scrollbar placement (inside `right_frame`)
- **Horizontal scrollbar** (`self.hscroll`) — child of `right_frame`, at `row=1, column=0`, spans full width under time columns. Drives `_scroll_table_x`.
- **Vertical scrollbar** (`vs`) — child of `right_frame`, at `row=0, column=1`. Shared between both trees via `_sync_scroll_y` (uses `yview(*args)` to forward scrollbar args to both trees).

### Scroll sync methods
- `_scroll_table_x(*args)` — horizontal scroll only affects right tree.
- `_sync_scroll_y(*args)` — vertical scrollbar drives both trees via `yview(*args)`.
- `_sync_results_x(scrollbar, first, last)` — updates horizontal scrollbar from right tree's x-scroll position.
- `_sync_results_y(scrollbar, first, last)` — right tree y-scroll pushes to left tree (`yview_moveto(float(first))`) + updates vertical scrollbar.

### Canvas drawing
- **`_draw_left_results()`** — draws the frozen param column on `self.left_results`. No alternating colors (single column).
- **`_draw_right_results()`** — draws time columns on `self.results`. Alternating column colors apply per-column-index. Text truncation for long values.
- Both use `_schedule_results_redraw()` which gates with `self._results_redraw_pending` flag and schedules via `root.after(0, ...)`.

### Selection sync
- `_on_left_select()` / `_on_right_select()` — keep row selection in sync between trees. Clicking a row in either tree highlights the same row ID in both.
- Row IDs are explicit strings: `"row_day"`, `"row_{key}"` (e.g., `"row_wind_speed"`).

### Canvas mouse forwarding (right canvas only)
- `_results_press`, `_results_motion`, `_results_release`, `_results_double_click` — all operate on `self.right_tree`. They translate canvas coordinates to tree widget coordinates to forward clicks through the Canvas overlay.
- Left canvas has **no** mouse bindings (left tree handles selection natively).

### Data population (`_populate`)
- Populates both trees with matching row IDs. Left tree gets `[label]`, right tree gets time values.
- Left tree heading is empty (clean frozen column look). Right tree headings show weekday names.

### Detail dialog
- `on_double_click()` — uses `self.right_tree` for column identification and data reading.
- `_show_detail()` — reads from both trees to build the detail view.

## Mouse wheel
- `_results_wheel()` — on right canvas, scrolls **both** trees vertically (horizontal scroll is handled by scrollbar only).

## Wind Display
- 16-point compass (N, NNE, NE, …, NNW) at 22.5° intervals.
- Arrow shows where wind is going (180° added to the "from" direction reported by Open-Meteo).

## Color Palette
Dark/sober theme using custom ttk.Style("clam"):
- BG = `#000000`
- CELL_BG = `#333131`
- HEADER_BG = `#7c808b`
- ACCENT = `#8A8A8A`

## Key Behaviors
- Entry box is updated to the resolved location name on successful search.
- Model label in status bar is only updated on success (not before fetch).
- Startup search is deferred via `root.after(100, ...)` so the window appears immediately.
- Closing during fetch bumps request_id so late results are treated as stale.
- Daemon threads ensure clean exit.

## Current State (as of 2025-01-03)
- Frozen column feature is **fully implemented and working**. Scrollbars are properly aligned inside `right_frame`. Vertical scroll syncs between both trees. Horizontal scrollbar spans the full width under time columns.
- No known bugs or pending tasks.
