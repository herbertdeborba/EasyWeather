#!/usr/bin/env python3
"""
EasyWeather — Weather Forecast Viewer
=====================================
Desktop app that fetches weather forecast data (via Open-Meteo API,
a reliable open-source weather API) and displays it in a transposed table:
  - ROWS    = parameters (wind speed, direction, temp, etc.)
  - COLUMNS = time periods

Usage:  python main.py

Last searched city and a clickable history of recent cities are persisted to
city_history.json
so the search box retains your preference across launches. If nothing is saved,
the default city "Florianópolis" is used on first run.
"""

import json
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox, font
from datetime import datetime
from urllib.request import urlopen, Request
from urllib.parse import quote
import webbrowser
import threading
import queue

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL  = "https://api.open-meteo.com/v1/forecast"

HOURS_SHOW = 120          # 5 days of hourly data

# Single source of truth for Open-Meteo hourly fields requested
HOURLY_FIELDS = [
    "temperature_2m", "apparent_temperature",
    "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
    "relative_humidity_2m",
    "precipitation", "cloud_cover",
    "visibility", "surface_pressure",
]

PARAMS = [
    ("⏱ Time",           "time",         "",     "time"),
    ("💨 Wind (km/h)",    "wind_speed",   "km/h", "number"),
    ("🌬 Gusts (km/h)",   "gusts",        "km/h", "number"),
    ("🧭 Dir",           "wind_dir",     "",     "number"),
    ("🌡 Temp (°C)",      "temp",         "°C",   "number"),
    ("🥶 Feels (°C)",     "app_temp",     "°C",   "number"),
    ("💧 Humidity (%)",   "humidity",     "%",    "number"),
    ("🌧 Precip (mm)",    "precip",       "mm",   "number"),
    ("☁  Cloud (%)",      "cloud",        "%",    "number"),
    ("👁 Vis (km)",       "visibility",   "km",   "number"),
    ("📊 Pressure (hPa)", "pressure",     "hPa",  "number"),
]

OPEN_METEO_URL = "https://open-meteo.com"

# Available weather models for the forecast API
# Each entry: (api_key, display_name)
AVAILABLE_MODELS = [
    ("best_match", "Best Match"),
    ("ecmwf_ifs025", "ECMWF IFS 0.25°"),
    ("ecmwf_ifs",  "ECMWF IFS HRES 9km"),
    ("gfs_global",   "NOAA GFS Global"),
    ("ncep_gfs_seamless",  "NCEP GFS Seamless"),
    ("dwd_icon_seamless",  "DWD ICON Seamless"),
]
DEFAULT_MODEL = AVAILABLE_MODELS[0][0]

HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "city_history.json")

DEFAULT_CITY = "Florianópolis"
MAX_HISTORY  = 8          # how many recent cities are kept as clickable chips

# Colors — the whole UI is drawn from this one palette
BG        = "#000000"     # window background; text on light fields
CELL_BG   = "#333131"     # table cells, scrollbar troughs, history chips
CELL_ALT_BG = "#292727"   # alternating forecast columns
GREY      = "#4B4B46"     # borders, pressed controls
HEADER_BG = "#7c808b"     # buttons, scrollbar thumbs, table headings
ACCENT    = "#8A8A8A"     # hover, selection
LIGHT_GREY = "#a0a0a0"    # secondary text
WHITE     = "#ffffff"     # text; text fields; focus outline


# ---------------------------------------------------------------------------
# File persistence helpers (last-searched city)
# ---------------------------------------------------------------------------

def _read_data():
    """Return the stored JSON dict (empty dict if missing/corrupt)."""
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _save_state(last_search, history, model=None):
    """Write last searched city + history list (creating the folder if needed)."""
    os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
    data = {"last_search": last_search, "history": history}
    if model is not None:
        data["model"] = model
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def load_last_searched():
    """Return the last searched city, or None if not yet saved."""
    return _read_data().get("last_search")


def load_last_model():
    """Return the last chosen model key, or None if not yet saved."""
    saved = _read_data().get("model")
    if saved and any(saved == m[0] for m in AVAILABLE_MODELS):
        return saved
    return None


def model_display_name(key):
    """Return the display name for a model key, or the key itself."""
    for k, name in AVAILABLE_MODELS:
        if k == key:
            return name
    return key


def load_history():
    """Return the list of recent cities (most recent first)."""
    hist = _read_data().get("history", [])
    if not isinstance(hist, list):
        return []
    return [c for c in hist if isinstance(c, str) and c.strip()][:MAX_HISTORY]


# ---------------------------------------------------------------------------
# Data fetching
# ---------------------------------------------------------------------------

def _json_get(url):
    """Simple JSON GET helper (no external deps)."""
    req = Request(url, headers={"User-Agent": "EasyWeather/1.0"})
    with urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def fetch_forecast(city, model=None):
    """Return (location_string, hours, (latitude, longitude)) or raise."""
    geo_url = f"{GEOCODING_URL}?name={quote(city)}&count=1"
    geo = _json_get(geo_url)
    if not geo.get("results"):
        raise ValueError(f"Location '{city}' not found. Try another name.")

    loc = geo["results"][0]
    lat, lon = loc["latitude"], loc["longitude"]
    tz = loc.get("timezone", "UTC")
    loc_str = ", ".join(p for p in (loc["name"], loc.get("admin1"), loc.get("country")) if p)

    qs = "&".join(f"hourly={p}" for p in HOURLY_FIELDS)
    model_part = f"&models={model}" if model else ""
    fc_url = (
        f"{FORECAST_URL}?latitude={lat}&longitude={lon}"
        f"&{qs}&timezone={quote(tz)}&forecast_days=5{model_part}"
    )
    h = _json_get(fc_url)["hourly"]

    hours = []
    limit = min(HOURS_SHOW, len(h["time"]))
    for i in range(limit):
        vis_raw = h["visibility"][i]    
        hours.append({
            "time":       h["time"][i],
            "wind_speed": h["wind_speed_10m"][i],
            "gusts":      h["wind_gusts_10m"][i],
            "wind_dir":   h["wind_direction_10m"][i],
            "temp":       h["temperature_2m"][i],
            "app_temp":   h["apparent_temperature"][i],
            "humidity":   h["relative_humidity_2m"][i],
            "precip":     h["precipitation"][i],
            "cloud":      h["cloud_cover"][i],
            "visibility": vis_raw / 1000 if vis_raw is not None else None,
            "pressure":   h["surface_pressure"][i],
        })

    return loc_str, hours, (lat, lon)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def fmt_header_date(ts_str):
    """'2026-01-01T14:00' -> ('Thu', '01 Jan')"""
    dt = datetime.fromisoformat(ts_str)
    return dt.strftime("%a"), dt.strftime("%d %b")


def format_coordinates(latitude, longitude):
    """Format coordinates as degrees with compass directions."""
    lat_direction = "N" if latitude >= 0 else "S"
    lon_direction = "E" if longitude >= 0 else "W"
    return (
        f"{abs(latitude):.4f}° {lat_direction}, "
        f"{abs(longitude):.4f}° {lon_direction}"
    )


def wind_arrow(deg):
    """Return a unicode arrow for where the wind is blowing TOWARD.

    Open-Meteo's wind_direction_10m is the "from" direction; the arrow is
    inverted (+180°) so it points to the destination cardinal the wind
    flows to (e.g. NW 304° -> arrow ↙, i.e. toward SW).
    """
    if deg is None:
        return "·"
    arrows = ["↑", "↗", "→", "↘", "↓", "↙", "←", "↖"]
    return arrows[round(((deg + 180) % 360) / 45) % 8]


def wind_cardinal(deg):
    if deg is None:
        return "-"
    points = [
        "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
        "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
    ]
    return points[round(deg / 22.5) % 16]


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------

class EasyWeatherApp:
    def __init__(self, root):
        self.root = root
        self.root.title("🌤 EasyWeather — Forecast Viewer")
        self.root.geometry("1400x800")
        self.root.minsize(900, 550)

        self.history = load_history()
        self.last_city = load_last_searched()  # preserved across failed searches

        # Background-fetch infrastructure
        self._queue = queue.Queue()
        self._request_id = 0
        self._poller_active = False

        self._build_style()
        self._build_ui()
        self._bind_events()

    # -- styling ----------------------------------------------------------
    def _build_style(self):
        s = ttk.Style()
        try:
            s.theme_use("clam")
        except Exception:
            pass

        # Base colors inherited by every widget, replacing clam's defaults
        s.configure(".", background=BG, foreground=WHITE, font=("Segoe UI", 9),
                    bordercolor=GREY, troughcolor=CELL_BG, arrowcolor=WHITE,
                    selectbackground=ACCENT, selectforeground=WHITE)
        s.map(".", selectbackground=[("!focus", GREY)])
        s.configure("TFrame", background=BG)
        s.configure("TLabel", background=BG, foreground=WHITE)

        s.configure("Header.TLabel", background=BG, foreground=WHITE,
                    font=("Segoe UI", 22, "bold"))
        s.configure("Sub.TLabel", background=BG, foreground=LIGHT_GREY,
                    font=("Segoe UI", 10))
        s.configure("Search.TFrame", background=BG)
        s.configure("Status.TLabel", background=BG, foreground=GREY,
                    font=("Segoe UI", 9))
        s.configure("Loc.TLabel", background=BG, foreground=ACCENT,
                    font=("Segoe UI", 13, "bold"))
        s.configure("Icon.TLabel", background=BG, foreground=WHITE,
                    font=("Segoe UI", 10))

        def flat(color):
            """A surface and its bevel in one color, so it is drawn flat."""
            return dict(background=color, lightcolor=color, darkcolor=color)

        # Text fields (search box, model dropdown): BG text on a WHITE field,
        # outlined in WHITE while focused
        for name in ("TEntry", "TCombobox"):
            s.configure(name, foreground=BG, fieldbackground=WHITE,
                        insertcolor=BG)
            s.map(name, bordercolor=[("focus", WHITE)])
        # These maps replace clam's readonly/focus colors, which would
        # otherwise win; the selection is hidden since the text is not editable.
        s.map("TCombobox",
              foreground=[("readonly", BG)],
              fieldbackground=[("readonly", WHITE)],
              selectforeground=[("readonly", BG)],
              selectbackground=[("readonly", WHITE)])
        # The dropdown list is a classic Tk listbox, colored via the option db
        for opt, color in (("background", WHITE), ("foreground", BG),
                           ("selectBackground", ACCENT),
                           ("selectForeground", WHITE)):
            self.root.option_add(f"*TCombobox*Listbox.{opt}", color)

        # Controls (buttons, field edges, dropdown arrow, scrollbars) share
        # one color per state
        for name in ("TButton", "TEntry", "TCombobox", "TScrollbar"):
            s.configure(name, **flat(HEADER_BG))
            s.map(name, arrowcolor=[("disabled", LIGHT_GREY)],
                  **flat([("disabled", CELL_BG), ("pressed", GREY),
                          ("active", ACCENT)]))

        # History row
        s.configure("Hist.TFrame", background=BG)
        s.configure("HistLabel.TLabel", background=BG, foreground=LIGHT_GREY,
                    font=("Segoe UI", 9))
        s.configure("Chip.TButton", background=CELL_BG, padding=(10, 3),
                    borderwidth=0)
        s.configure("Clear.TButton", background=BG, foreground=LIGHT_GREY,
                    font=("Segoe UI", 9), padding=(8, 3), borderwidth=0)
        s.map("Clear.TButton", foreground=[("active", ACCENT)],
              background=[("active", BG)])

        # Clickable link look (underline is set through the font)
        s.configure("Link.TLabel", background=BG, foreground=WHITE,
                    font=("Segoe UI", 9, "underline"))

        # Detail dialog styles
        s.configure("DlgTitle.TLabel", background=BG, foreground=WHITE,
                    font=("Segoe UI", 14, "bold"))
        s.configure("DlgTime.TLabel", background=BG, foreground=ACCENT,
                    font=("Segoe UI", 11, "bold"))
        s.configure("DlgRow.TLabel", background=BG, foreground=WHITE,
                    font=("Consolas", 10))

        s.configure("Treeview", background=CELL_BG, foreground=WHITE,
                    fieldbackground=CELL_BG, lightcolor=CELL_BG,
                    font=("Consolas", 9), rowheight=24)
        s.map("Treeview", background=[("selected", ACCENT)],
              foreground=[("selected", WHITE)],
              bordercolor=[("focus", WHITE)])
        s.configure("Treeview.Heading", foreground=WHITE,
                    font=("Segoe UI", 9, "bold"), padding=5,
                    **flat(HEADER_BG))
        s.map("Treeview.Heading", background=[("active", HEADER_BG)])

    # -- layout -----------------------------------------------------------
    def _build_ui(self):
        self.root.configure(background=BG)
        self.root.grid_rowconfigure(2, weight=1)      # table row grows
        self.root.grid_columnconfigure(0, weight=1)

        # --- Header ---
        hdr = ttk.Frame(self.root, style="Search.TFrame", padding=(15, 10))
        hdr.grid(row=0, column=0, sticky="ew")

        ttk.Label(hdr, text="🌤  EasyWeather", style="Header.TLabel") \
            .grid(row=0, column=0, sticky="w")

        self.lbl_loc = ttk.Label(hdr, text="", style="Loc.TLabel")
        self.lbl_loc.grid(row=1, column=0, sticky="w")

        sf = ttk.Frame(hdr, style="Search.TFrame")
        sf.grid(row=2, column=0, sticky="w", pady=(6, 10))

        ttk.Label(sf, text="🔍  ", style="Icon.TLabel").grid(row=0, column=0)

        self.entry = ttk.Entry(sf, width=36, font=("Segoe UI", 11))
        self.entry.grid(row=0, column=1, sticky="w")

        self.btn_search = ttk.Button(sf, text="Search", command=self.do_search, width=10)
        self.btn_search.grid(row=0, column=2, padx=(10, 0))

        # Model selector dropdown
        self.model = load_last_model() or DEFAULT_MODEL
        ttk.Label(sf, text="Model: ", style="Icon.TLabel") \
            .grid(row=0, column=3, padx=(10, 0))
        model_names = [m[1] for m in AVAILABLE_MODELS]
        self.model_var = tk.StringVar(value=model_names[AVAILABLE_MODELS.index(
            next(m for m in AVAILABLE_MODELS if m[0] == self.model))])
        self.model_cb = ttk.Combobox(sf, textvariable=self.model_var,
                                     values=model_names, state="readonly",
                                     width=18)
        self.model_cb.grid(row=0, column=4, padx=(4, 0))

        # --- History bar (between search box and table) ---
        self.hist_frame = ttk.Frame(self.root, style="Hist.TFrame",
                                    padding=(15, 0, 15, 6))
        self.hist_frame.grid(row=1, column=0, sticky="ew")
        self._render_history()

        # --- Table area (two Treeviews: frozen param column + scrollable time columns) ---
        tbl_frame = ttk.Frame(self.root, style="Search.TFrame")
        tbl_frame.grid(row=2, column=0, sticky="nsew", padx=10, pady=5)
        tbl_frame.grid_rowconfigure(0, weight=1)
        tbl_frame.grid_columnconfigure(1, weight=1)  # right side grows

        self.results_font = font.Font(root=self.root, family="Consolas", size=9)
        self._results_redraw_pending = False

        # -- Left frame: frozen parameter column --
        left_frame = ttk.Frame(tbl_frame, style="Search.TFrame")
        left_frame.grid(row=0, column=0, sticky="nsew")
        left_frame.grid_rowconfigure(0, weight=1)
        left_frame.grid_columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(left_frame, show="headings", columns=("param",))
        self.tree.column("param", width=140, minwidth=110, anchor="w",
                         stretch=False)
        self.left_results = tk.Canvas(left_frame, background=CELL_BG,
                                      borderwidth=0, highlightthickness=0)

        self.tree.grid(row=0, column=0, sticky="nsew")

        # -- Right frame: scrollable time columns --
        right_frame = ttk.Frame(tbl_frame, style="Search.TFrame")
        right_frame.grid(row=0, column=1, sticky="nsew")
        right_frame.grid_rowconfigure(0, weight=1)
        right_frame.grid_columnconfigure(0, weight=1)

        self.right_tree = ttk.Treeview(right_frame, show="headings")
        self.results = tk.Canvas(right_frame, background=CELL_BG,
                                 borderwidth=0, highlightthickness=0)

        # ttScrollbars — vertical is shared (syncs both trees), horizontal is right-only.
        # Scrollbars live in right_frame so they track its bounds.
        self.hscroll = ttk.Scrollbar(
            right_frame, orient="horizontal", command=self._scroll_table_x)
        vs = ttk.Scrollbar(right_frame, orient="vertical",
                           command=self._sync_scroll_y)

        self.right_tree.configure(
            xscrollcommand=lambda first, last:
                self._sync_results_x(self.hscroll, first, last),
            yscrollcommand=lambda first, last:
                self._sync_results_y(vs, first, last))

        self.right_tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="nsew")
        self.hscroll.grid(row=1, column=0, sticky="ew")

        # -- Bindings (left tree: selection sync only) --
        self.tree.bind("<Configure>", self._schedule_results_redraw)
        self.tree.bind("<ButtonRelease-1>", self._schedule_results_redraw, add="+")
        self.tree.bind("<<TreeviewSelect>>", self._on_left_select)

        # -- Bindings (right tree: full interaction) --
        self.right_tree.bind("<Double-1>", self.on_double_click)
        self.right_tree.bind("<MouseWheel>", self._results_wheel)
        self.right_tree.bind("<Configure>", self._schedule_results_redraw)
        self.right_tree.bind("<ButtonRelease-1>", self._schedule_results_redraw, add="+")
        self.right_tree.bind("<<TreeviewSelect>>", self._on_right_select)
        self.results.bind("<ButtonPress-1>", self._results_press)
        self.results.bind("<B1-Motion>", self._results_motion)
        self.results.bind("<ButtonRelease-1>", self._results_release)
        self.results.bind("<Double-Button-1>", self._results_double_click)
        self.results.bind("<MouseWheel>", self._results_wheel)
        self.results.bind("<Button-4>", self._results_wheel)
        self.results.bind("<Button-5>", self._results_wheel)

        # --- Status bar with clickable Open-Meteo link ---
        status_frame = ttk.Frame(self.root, style="Search.TFrame")
        status_frame.grid(row=3, column=0, sticky="w", padx=15, pady=5)

        self.lbl_status_msg = ttk.Label(status_frame, text="", style="Status.TLabel")
        self.lbl_status_msg.grid(row=0, column=0, sticky="ew", padx=(0, 15))

        self.lbl_model_link = ttk.Label(status_frame,
                               text=f"🌐 {OPEN_METEO_URL} (Model: {model_display_name(self.model)})",
                               style="Link.TLabel", cursor="hand2")
        self.model_cb.bind("<<ComboboxSelected>>", lambda e: self.do_search())
        self.lbl_model_link.grid(row=0, column=1)
        self.lbl_model_link.bind("<Button-1>", lambda e: webbrowser.open(OPEN_METEO_URL))

    # -- events -----------------------------------------------------------
    def _bind_events(self):
        self.entry.bind("<Return>", lambda e: self.do_search())
        self.root.bind("<Control-f>", lambda e: self.entry.focus_set())
        # Single registration of the close handler
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # -- actions ----------------------------------------------------------
    def do_search(self):
        city = self.entry.get().strip()
        if not city:
            messagebox.showwarning("Input", "Please enter a city name.")
            self.entry.focus_set()
            return

        # Resolve the selected model from the combobox display name
        sel_name = self.model_var.get()
        model_key = None
        for k, name in AVAILABLE_MODELS:
            if name == sel_name:
                model_key = k
                break

        # Bump request id so older in-flight results are discarded
        self._request_id += 1
        req_id = self._request_id

        # Disable button and show searching status
        self.btn_search.configure(state="disabled")
        self._status_msg(f"Searching for '{city}' …")
        self.root.update_idletasks()

        # Start worker thread
        t = threading.Thread(
            target=self._fetch_worker, args=(req_id, city, model_key),
            daemon=True
        )
        t.start()

        # Activate single poller if not already running
        if not self._poller_active:
            self._poller_active = True
            self._poll_queue()

    # -- background fetch -------------------------------------------------
    def _fetch_worker(self, req_id, city, model_key):
        """Run fetch_forecast in a thread and deliver the outcome on the queue."""
        try:
            result = fetch_forecast(city, model=model_key)
            self._queue.put((req_id, result))
        except Exception as exc:
            self._queue.put((req_id, exc))

    def _poll_queue(self):
        """Drain queued results; keep polling while a fetch is in-flight."""
        while True:
            try:
                req_id, payload = self._queue.get_nowait()
            except queue.Empty:
                break
            self._deliver_result(req_id, payload)

        # Keep polling only if a fetch is still in-flight
        if self._poller_active:
            self.root.after(100, self._poll_queue)

    def _deliver_result(self, req_id, payload):
        """Apply a fetch result or show an error (UI-thread safe)."""
        # Discard stale results from superseded searches
        if req_id != self._request_id:
            return

        # This is the result for the current request — stop the poller
        self._poller_active = False
        self.btn_search.configure(state="normal")

        if isinstance(payload, Exception):
            if isinstance(payload, ValueError):
                messagebox.showerror("Not Found", str(payload))
                self._status_msg("✗  Search failed.")
            else:
                messagebox.showerror("Error", f"Could not fetch data.\n\n{payload}")
                self._status_msg("✗  Network error.")
        else:
            loc_str, hours, coordinates = payload
            self.lbl_loc["text"] = loc_str
            self.last_city = loc_str
            self.entry.delete(0, tk.END)
            self.entry.insert(0, loc_str)
            # Resolve model key from current combobox selection
            _sel = self.model_var.get()
            _mk = None
            for _k, _n in AVAILABLE_MODELS:
                if _n == _sel:
                    _mk = _k
                    break
            self.lbl_model_link.configure(
                text=f"🌐 {OPEN_METEO_URL} (Model: {model_display_name(_mk)})"
            )
            self._populate(hours)
            self._add_to_history(loc_str)
            self._status_msg(
                f"✓  {len(hours)} hours loaded for {loc_str} "
                f"({format_coordinates(*coordinates)})"
            )

    # -- history ----------------------------------------------------------
    def _add_to_history(self, city):
        """Put *city* at the front of the history (no duplicates) and persist."""
        self.history = [c for c in self.history if c.lower() != city.lower()]
        self.history.insert(0, city)
        self.history = self.history[:MAX_HISTORY]
        self._render_history()
        self._persist()

    def _render_history(self):
        """Rebuild the row of clickable city buttons."""
        for w in self.hist_frame.winfo_children():
            w.destroy()

        if not self.history:
            ttk.Label(self.hist_frame, text="No searches yet",
                      style="HistLabel.TLabel").pack(side="left")
            return

        ttk.Label(self.hist_frame, text="🕘 Recent:  ",
                  style="HistLabel.TLabel").pack(side="left")

        for city in self.history:
            ttk.Button(self.hist_frame, text=city, style="Chip.TButton",
                       cursor="hand2",
                       command=lambda c=city: self._search_from_history(c)) \
                .pack(side="left", padx=(0, 6))

        ttk.Button(self.hist_frame, text="✕ Clear", style="Clear.TButton",
                   cursor="hand2", command=self._clear_history) \
            .pack(side="left", padx=(6, 0))

    def _search_from_history(self, city):
        """Fill the search box with *city* and run the search."""
        self.entry.delete(0, tk.END)
        self.entry.insert(0, city)
        self.do_search()

    def _clear_history(self):
        self.history = []
        self._render_history()
        self._persist()

    def _persist(self):
        """Save last successful city + history + model; never raise."""
        try:
            sel_name = self.model_var.get()
            model_key = None
            for k, name in AVAILABLE_MODELS:
                if name == sel_name:
                    model_key = k
                    break
            _save_state(self.last_city, self.history, model=model_key)
        except Exception as exc:
            print(f"[EasyWeather] Warning saving history: {exc}", file=sys.stderr)

    # -- table ------------------------------------------------------------
    def _scroll_table_x(self, *args):
        """Horizontal scroll only affects the right (time) tree."""
        self.right_tree.xview(*args)
        self._schedule_results_redraw()

    def _sync_scroll_y(self, *args):
        """Shared vertical scrollbar callback — drives both trees."""
        self.tree.yview(*args)
        self.right_tree.yview(*args)
        self._schedule_results_redraw()

    def _sync_results_x(self, scrollbar, first, last):
        scrollbar.set(first, last)
        self._schedule_results_redraw()

    def _sync_results_y(self, scrollbar, first, last):
        """Right tree yscroll — pushes to left tree + scrollbar."""
        self.tree.yview_moveto(float(first))
        scrollbar.set(first, last)
        self._schedule_results_redraw()

    def _schedule_results_redraw(self, _event=None):
        if not self._results_redraw_pending:
            self._results_redraw_pending = True
            self.root.after(0, self._draw_left_results)
            self.root.after(0, self._draw_right_results)

    # -- left canvas (frozen param column) --------------------------------
    def _draw_left_results(self):
        """Draw the frozen parameter-name column on the left canvas."""
        self._results_redraw_pending = False
        rows = [(item, self.tree.bbox(item)) for item in self.tree.get_children()]
        rows = [(item, bbox) for item, bbox in rows if bbox]
        if not rows:
            self.left_results.place_forget()
            return

        top = rows[0][1][1]
        width = self.tree.winfo_width() - 2
        height = self.tree.winfo_height() - top - 1
        if width <= 0 or height <= 0:
            self.left_results.place_forget()
            return

        self.left_results.place(x=1, y=top, width=width, height=height)
        self.left_results.delete("all")
        selected = set(self.tree.selection())
        for item, bbox in rows:
            y = bbox[1] - top
            cell = self.tree.bbox(item, "param")
            if not cell:
                continue
            x = cell[0] - 1
            cell_width, cell_height = cell[2], cell[3]
            background = ACCENT if item in selected else CELL_BG
            self.left_results.create_rectangle(
                x, y, x + cell_width, y + cell_height,
                fill=background, outline=background)
            value = self.tree.set(item, "param")
            while value and self.results_font.measure(value) > cell_width - 8:
                value = value[:-1]
            self.left_results.create_text(
                x + 4, y + cell_height / 2, text=value, anchor="w",
                fill=WHITE, font=self.results_font)

    # -- right canvas (scrollable time columns) ---------------------------
    def _draw_right_results(self):
        """Draw the scrollable time-value columns on the right canvas."""
        rows = [(item, self.right_tree.bbox(item)) for item in self.right_tree.get_children()]
        rows = [(item, bbox) for item, bbox in rows if bbox]
        if not rows:
            self.results.place_forget()
            return

        top = rows[0][1][1]
        width = self.right_tree.winfo_width() - 2
        height = self.right_tree.winfo_height() - top - 1
        if width <= 0 or height <= 0:
            self.results.place_forget()
            return

        self.results.place(x=1, y=top, width=width, height=height)
        self.results.delete("all")
        selected = set(self.right_tree.selection())
        columns = self.right_tree["columns"]
        for item, bbox in rows:
            y = bbox[1] - top
            for index, column in enumerate(columns):
                cell = self.right_tree.bbox(item, column)
                if not cell:
                    continue
                x = cell[0] - 1
                cell_width, cell_height = cell[2], cell[3]
                if x + cell_width <= 0 or x >= width:
                    continue
                background = ACCENT if item in selected else (
                    CELL_ALT_BG if index % 2 == 0 else CELL_BG)
                self.results.create_rectangle(
                    x, y, x + cell_width, y + cell_height,
                    fill=background, outline=background)
                value = self.right_tree.set(item, column)
                while value and self.results_font.measure(value) > cell_width - 8:
                    value = value[:-1]
                text_x = x + cell_width / 2
                self.results.create_text(
                    text_x, y + cell_height / 2, text=value, anchor="center",
                    fill=WHITE, font=self.results_font)

    # -- selection sync between trees -------------------------------------
    def _on_left_select(self, _event=None):
        """Sync left-tree selection to right tree."""
        for item in self.tree.selection():
            self.right_tree.selection_add(item)
        for item in set(self.right_tree.selection()) - set(self.tree.selection()):
            self.right_tree.selection_remove(item)
        self._schedule_results_redraw()

    def _on_right_select(self, _event=None):
        """Sync right-tree selection to left tree."""
        for item in self.right_tree.selection():
            self.tree.selection_add(item)
        for item in set(self.tree.selection()) - set(self.right_tree.selection()):
            self.tree.selection_remove(item)
        self._schedule_results_redraw()

    # -- canvas mouse forwarding ------------------------------------------
    def _results_press(self, event):
        self.right_tree.focus_set()
        x = event.x + self.results.winfo_x()
        y = event.y + self.results.winfo_y()
        item = self.right_tree.identify_row(y)
        if item and event.state & 1:
            rows = self.right_tree.get_children()
            anchor = self.right_tree.focus() or item
            start, end = sorted((rows.index(anchor), rows.index(item)))
            self.right_tree.selection_set(rows[start:end + 1])
        elif item and event.state & 4:
            if item in self.right_tree.selection():
                self.right_tree.selection_remove(item)
            else:
                self.right_tree.selection_add(item)
            self.right_tree.focus(item)
        else:
            # Calling Tk's handler directly preserves canvas double-click detection.
            self.right_tree.tk.call("ttk::treeview::Press", self.right_tree, x, y)
        self._schedule_results_redraw()

    def _results_motion(self, event):
        self.right_tree.tk.call("ttk::treeview::Drag", self.right_tree,
                                event.x + self.results.winfo_x(),
                                event.y + self.results.winfo_y())

    def _results_release(self, event):
        self.right_tree.tk.call("ttk::treeview::Release", self.right_tree,
                                event.x + self.results.winfo_x(),
                                event.y + self.results.winfo_y())
        self._schedule_results_redraw()

    def _results_double_click(self, event):
        event.x += self.results.winfo_x()
        event.y += self.results.winfo_y()
        self.on_double_click(event)

    def _results_wheel(self, event):
        if event.num == 4:
            units = -1
        elif event.num == 5:
            units = 1
        else:
            units = -max(1, abs(event.delta) // 120) * (1 if event.delta > 0 else -1)
        self.tree.yview_scroll(units, "units")
        self.right_tree.yview_scroll(units, "units")
        self._schedule_results_redraw()
        return "break"

    def _populate(self, hours):
        """Populate both treeviews with transposed data (params as rows)."""
        n_cols = len(hours)

        # -- Clear existing rows from both trees --
        for i in self.tree.get_children():
            self.tree.delete(i)
        for i in self.right_tree.get_children():
            self.right_tree.delete(i)

        # -- Configure right-tree columns (time data) --
        time_cols = [f"t{i}" for i in range(n_cols)]
        self.right_tree["columns"] = time_cols

        header_dates = [fmt_header_date(hour["time"]) for hour in hours]
        for idx, (weekday, date) in enumerate(header_dates):
            col_id = f"t{idx}"
            self.right_tree.column(col_id, width=72, minwidth=55, anchor="center",
                                   stretch=False)
            self.right_tree.heading(col_id, text=weekday)

        # -- Insert rows into both trees (same item IDs) --
        date_values = [date for _, date in header_dates]
        self.tree.insert("", "end", iid="row_day", values=["📅 Day"])
        self.right_tree.insert("", "end", iid="row_day", values=date_values)

        for label, key, unit, vtype in PARAMS:
            param_val = [label]
            time_vals = []
            for h in hours:
                raw = h.get(key)
                if raw is None:
                    time_vals.append("-")
                elif key == "wind_dir":
                    time_vals.append(f"{wind_arrow(raw)} {wind_cardinal(raw)} {round(raw)}°")
                elif vtype == "number":
                    time_vals.append(f"{raw:g}")
                elif vtype == "time":
                    time_vals.append(datetime.fromisoformat(raw).strftime("%H:%M"))
                else:
                    time_vals.append(str(raw))

            iid = f"row_{key}"
            self.tree.insert("", "end", iid=iid, values=param_val)
            self.right_tree.insert("", "end", iid=iid, values=time_vals)

        self._schedule_results_redraw()

    # -- detail dialog ----------------------------------------------------
    def on_double_click(self, event):
        if self.right_tree.identify_region(event.x, event.y) not in ("cell", "heading"):
            return
        # identify_column returns display columns as "#1", "#2", ...
        # The right tree only has time columns, so #1 is t0.
        try:
            display_idx = int(self.right_tree.identify_column(event.x).lstrip("#"))
        except ValueError:
            return
        if display_idx < 1:
            return
        self._show_detail(display_idx - 1)

    def _show_detail(self, idx):
        """Show a detail dialog for the selected time column."""
        cid = f"t{idx}"
        if cid not in self.right_tree["columns"]:
            messagebox.showwarning("Warning", "No data available for this column.")
            return

        items = []
        left_children = list(self.tree.get_children())
        right_children = list(self.right_tree.get_children())
        for i, rid in enumerate(right_children):
            param_label = self.tree.set(left_children[i], "param") if i < len(left_children) else ""
            items.append((param_label, self.right_tree.set(rid, cid)))

        if not items:
            return

        dlg = tk.Toplevel(self.root)
        dlg.title("⏱  Time Detail")
        dlg.geometry("340x420")
        dlg.transient(self.root)
        dlg.configure(bg=BG)

        ttk.Label(dlg, text="📋  Time Period Detail",
                  style="DlgTitle.TLabel").pack(pady=(12, 4))

        ttk.Label(dlg, text=f"⏱  {items[0][1]}",
                  style="DlgTime.TLabel").pack(pady=4)

        ttk.Separator(dlg, orient="horizontal").pack(fill="x", padx=15, pady=8)

        frame = ttk.Frame(dlg)
        frame.pack(fill="both", expand=True, padx=20, pady=5)

        for label, val in items[1:]:
            ttk.Label(frame, text=f"{label}:  {val}",
                      style="DlgRow.TLabel").pack(anchor="w", pady=2)

        ttk.Separator(dlg, orient="horizontal").pack(fill="x", padx=15, pady=8)

        ttk.Button(dlg, text="Close", command=dlg.destroy, width=12) \
            .pack(pady=(0, 12))
        dlg.bind("<Escape>", lambda e: dlg.destroy())

        dlg.update_idletasks()  # ensure window is viewable before grab
        dlg.grab_set()
        dlg.focus_set()
        dlg.wait_window()

    # -- status -----------------------------------------------------------
    def _status_msg(self, msg):
        self.lbl_status_msg["text"] = msg

    # -- lifecycle --------------------------------------------------------
    def _on_close(self):
        """Persist the last searched city, then ALWAYS close the window."""
        # Bump request id so any late result is treated as stale
        self._request_id += 1
        try:
            self._persist()
        finally:
            self.root.destroy()

    # -- startup helper ---------------------------------------------------
    def _load_persisted_city(self):
        """Load last-searched city (or default), populate the entry, and fetch forecast."""
        city = load_last_searched() or DEFAULT_CITY
        self.entry.delete(0, tk.END)
        self.entry.insert(tk.END, city)
        self.entry.focus_set()
        self.do_search()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    root = tk.Tk()
    app = EasyWeatherApp(root)

    # Centre window using the configured size (winfo_width is unreliable
    # before the window is first mapped)
    root.update_idletasks()
    w, h = 1400, 800
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    x = max((sw - w) // 2, 0)
    y = max((sh - h) // 2, 0)
    root.geometry(f"{w}x{h}+{x}+{y}")

    # Start the search after the window is on screen
    root.after(100, app._load_persisted_city)

    root.mainloop()


if __name__ == "__main__":
    main()
