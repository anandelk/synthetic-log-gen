#!/usr/bin/env python3
"""
brokenbbooked_log_gen.py — Synthetic Log Generator for BrokenBtBooked

BrokenBtBooked: Budget Travel & Hostel Booking Platform

Username sources (pick one):
  --names-file /path/users.txt   One username per line; highest priority
  --realistic-names              Faker-generated names (requires pip install faker)
  (neither)                      Generated IDs like traveller_48291 (default)
"""

import argparse
import random
import signal
import sys
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_SHARED_DIR = _SCRIPT_DIR.parent / "shared"
sys.path.insert(0, str(_SHARED_DIR))

from silent_check import run_silent_checks
from precheck import run_visible_prechecks
from hostname_check import get_confirmed_hostname
from app_writer import AppWriter
from version import VERSION

APP_NAME = "brokenbbooked"
DEFAULT_OUTPUT_DIR = "/var/log/httpd/"
MODE_FILE = "/tmp/brokenbbooked_mode"
FIRST_RUN_MARKER = ".brokenbbooked_first_run_done"

TRAFFIC_MODES  = ["bau", "burst", "bottleneck", "high-error", "net-drop", "cruise"]
CRUISE_MODES   = ["bau", "burst", "bottleneck", "high-error", "net-drop"]
CRUISE_WEIGHTS = [40, 20, 15, 15, 10]
CRUISE_MIN_SECS = 120
CRUISE_MAX_SECS = 720

STATUS_WEIGHTS = {
    "bau":         {200: 65, 201: 10, 204: 5, 301: 4, 304: 6, 400: 3, 401: 2, 404: 3, 500: 2},
    "burst":       {200: 60, 201: 8,  204: 4, 301: 3, 304: 5, 400: 5, 401: 3, 404: 4, 500: 4, 503: 4},
    "bottleneck":  {200: 45, 201: 5,  204: 2, 301: 2, 304: 2, 400: 4, 401: 2, 404: 3, 502: 15, 503: 12, 504: 8},
    "high-error":  {200: 38, 201: 5,  204: 2, 301: 1, 304: 2, 400: 18, 401: 10, 403: 7, 404: 9, 500: 7, 503: 1},
    "net-drop":    {200: 52, 201: 5,  204: 3, 301: 2, 304: 3, 400: 6, 401: 3, 404: 4, 499: 14, 500: 5, 503: 3},
}
LATENCY_RANGES = {
    "bau":        (100,  400),
    "burst":      (150,  600),
    "bottleneck": (3000, 9000),
    "high-error": (200,  700),
    "net-drop":   (60,   4000),
}
EPS_MULTIPLIERS = {
    "bau": 1.0, "burst": 10.0, "bottleneck": 0.8, "high-error": 1.0, "net-drop": 0.5,
}
METRIC_RANGES = {
    "bau":        {"queue": (0, 15),    "db_pool_pct": (15, 40),  "error_rate": (0, 2),   "p95": (250, 450)},
    "burst":      {"queue": (60, 250),  "db_pool_pct": (80, 100), "error_rate": (1, 5),   "p95": (400, 700)},
    "bottleneck": {"queue": (200, 600), "db_pool_pct": (95, 100), "error_rate": (5, 14),  "p95": (5000, 10000)},
    "high-error": {"queue": (10, 70),   "db_pool_pct": (30, 65),  "error_rate": (28, 50), "p95": (350, 800)},
    "net-drop":   {"queue": (5, 120),   "db_pool_pct": (20, 85),  "error_rate": (8, 28),  "p95": (600, 5000)},
}
ENDPOINTS = [
    ("GET",  "/",                                "static",   80),
    ("GET",  "/search",                          "search",   150),
    ("POST", "/api/v1/search/hostels",            "search",   120),
    ("GET",  "/api/v1/search/hostels",            "search",   100),
    ("GET",  "/hostels/{id}",                    "browse",   80),
    ("GET",  "/api/v1/hostels/{id}",             "browse",   70),
    ("GET",  "/api/v1/hostels/{id}/availability","browse",   60),
    ("POST", "/api/v1/bookings",                 "booking",  60),
    ("GET",  "/api/v1/bookings/{id}",            "booking",  50),
    ("PUT",  "/api/v1/bookings/{id}",            "booking",  20),
    ("DELETE","/api/v1/bookings/{id}",           "booking",  10),
    ("POST", "/api/v1/payments",                "payment",  50),
    ("GET",  "/api/v1/payments/{id}/status",    "payment",  40),
    ("POST", "/api/v1/auth/login",              "login",    70),
    ("POST", "/api/v1/auth/logout",             "login",    25),
    ("GET",  "/api/v1/users/{id}",              "login",    40),
    ("GET",  "/itinerary",                      "itinerary",35),
    ("POST", "/api/v1/itinerary",               "itinerary",25),
    ("GET",  "/api/v1/reviews",                "review",   45),
    ("POST", "/api/v1/reviews",                "review",   20),
    ("GET",  "/assets/app.js",                  "static",   100),
    ("GET",  "/assets/style.css",               "static",   100),
    ("GET",  "/favicon.ico",                    "static",   50),
]
USER_AGENTS = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
    "BrokenBtBooked-App/2.1.0 (Android 14)",
    "BrokenBtBooked-App/2.1.0 (iOS 17.0)",
]
REGIONS = {
    "apac":  ["103.21.", "14.139.", "182.72.", "49.36."],
    "emea":  ["185.76.", "194.165.", "46.182.", "81.17."],
    "amer":  ["104.21.", "172.67.", "35.153.", "52.90."],
    "latam": ["179.60.", "190.60.", "200.68.", "186.10."],
}
MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

_running = True
_current_mode = "bau"
_cruise_active_mode = "bau"
_cruise_next_switch = 0.0
_rng = random.Random()
_tz  = timezone.utc

def _handle_sigint(sig, frame):
    global _running
    print("\n[BrokenBtBooked] Shutting down gracefully...")
    _running = False
signal.signal(signal.SIGINT, _handle_sigint)

def build_parser():
    p = argparse.ArgumentParser(
        prog="brokenbbooked_log_gen.py",
        description="BrokenBtBooked Synthetic Log Generator — Budget Travel & Hostel Booking",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
traffic modes: bau, burst, bottleneck, high-error, net-drop, cruise
username sources: --names-file FILE | --realistic-names | generated IDs (default)
--duration: 1800=30min  3600=1hr  86400=24hr  0=indefinite
"""
    )
    p.add_argument("--version",          action="version", version=f"%(prog)s {VERSION}")
    p.add_argument("--mode",             choices=["batch", "stream"], default="stream")
    p.add_argument("--traffic-mode",     choices=TRAFFIC_MODES, default=None)
    p.add_argument("--output-dir",       default=DEFAULT_OUTPUT_DIR)
    p.add_argument("--hours",            type=int, default=24)
    p.add_argument("--start",            default=None)
    p.add_argument("--end",              default=None)
    p.add_argument("--eps",              type=float, default=50.0)
    p.add_argument("--jitter",           type=float, default=15.0)
    p.add_argument("--duration",         type=int, default=0)
    p.add_argument("--seed",             type=int, default=None)
    p.add_argument("--metrics-interval", type=int, default=15)
    p.add_argument("--realistic-names",  action="store_true")
    p.add_argument("--names-file",       default=None, metavar="FILE",
                   help="Path to a text file with one username per line (overrides --realistic-names)")
    p.add_argument("--buffer-lines",     type=int, default=100)
    p.add_argument("--local-tz",         action="store_true")
    p.add_argument("--verbose",          action="store_true")
    return p

def prompt_mode():
    print()
    print("  Select traffic mode:")
    for i, m in enumerate(TRAFFIC_MODES, 1):
        tag = "  (default)" if m == "bau" else ("  ← auto random switching" if m == "cruise" else "")
        print(f"    {i}. {m}{tag}")
    print()
    try:
        choice = input("  Enter number [1]: ").strip()
    except (EOFError, KeyboardInterrupt):
        return "bau"
    if not choice: return "bau"
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(TRAFFIC_MODES): return TRAFFIC_MODES[idx]
    except ValueError: pass
    return "bau"

def _load_names_file(path):
    try:
        names = [l.strip() for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
        if names:
            print(f"[BrokenBtBooked] Loaded {len(names)} username(s) from {path}")
            return names
        print(f"[BrokenBtBooked] Warning: names file '{path}' is empty. Falling back to generated IDs.")
    except OSError as e:
        print(f"[BrokenBtBooked] Warning: cannot read names file '{path}': {e}. Falling back to generated IDs.")
    return None

def build_user_pool(size=2000, use_faker=False, names_file=None):
    custom_names = _load_names_file(names_file) if names_file else None
    faker = None
    if not custom_names and use_faker:
        try:
            from faker import Faker; faker = Faker()
        except ImportError:
            print("[BrokenBtBooked] Warning: faker not installed. Run: pip install faker")
    region_names = list(REGIONS.keys()); pool = []
    for _ in range(size):
        region = _rng.choice(region_names)
        prefix = _rng.choice(REGIONS[region])
        ip = prefix + str(_rng.randint(1, 254)) + "." + str(_rng.randint(1, 254))
        if custom_names:
            username = _rng.choice(custom_names)
        elif faker:
            username = faker.user_name()
        else:
            username = f"traveller_{_rng.randint(10000, 99999)}"
        pool.append({"session_id": str(uuid.UUID(int=_rng.getrandbits(128))),
                     "user_id":    str(uuid.UUID(int=_rng.getrandbits(128))),
                     "username":   username, "ip": ip, "region": region,
                     "device_type": _rng.choice(["mobile", "mobile", "desktop", "desktop"])})
    return pool

def _apache_ts(dt):
    offset = dt.strftime("%z") or "+0000"
    return dt.strftime(f"[%d/{MONTHS[dt.month-1]}/%Y:%H:%M:%S {offset}]")
def _pick_weighted(d): return _rng.choices(list(d.keys()), weights=list(d.values()), k=1)[0]
def _pick_endpoint():
    weights = [e[3] for e in ENDPOINTS]
    idx = _rng.choices(range(len(ENDPOINTS)), weights=weights, k=1)[0]
    method, path, event_type, _ = ENDPOINTS[idx]
    if "{id}" in path: path = path.replace("{id}", str(_rng.randint(10000, 99999)))
    return method, path, event_type
def _latency_us(mode):
    lo, hi = LATENCY_RANGES[mode]; ms = _rng.uniform(lo, hi)
    return int(ms * 1000), int(ms)

def make_access_line(user, mode, dt, request_id):
    method, path, event_type = _pick_endpoint()
    status = _pick_weighted(STATUS_WEIGHTS[mode])
    latency_us, latency_ms = _latency_us(mode)
    bytes_sent = _rng.randint(300, 20000) if status not in (204, 304, 499) else 0
    bytes_str = str(bytes_sent) if bytes_sent > 0 else "-"
    referer = (f"https://brokenbbooked.app{_rng.choice(['/search','/hostels','/booking'])}"
               if _rng.random() > 0.4 else "-")
    ua = _rng.choice(USER_AGENTS); ts = _apache_ts(dt)
    username = user["username"] if status not in (401, 403) else "-"
    line = (f'{user["ip"]} - {username} {ts} "{method} {path} HTTP/1.1" '
            f'{status} {bytes_str} "{referer}" "{ua}" {latency_us} "{request_id}"')
    return line, method, path, status, latency_ms, event_type

ERROR_MESSAGES = {
    "bau":        [("notice", "core",  "mod_rewrite: rewriting /hostels to /index.html"),
                   ("info",   "proxy", "connected to 127.0.0.1:8080")],
    "burst":      [("warn",   "proxy", "no spare servers; waiting for connection slot"),
                   ("notice", "mpm",   "worker slots near capacity — search traffic spike")],
    "bottleneck": [("error",  "proxy", "AH01114: HTTP: failed to make connection to backend: 127.0.0.1"),
                   ("crit",   "proxy", "AH01107: proxy: 504 Gateway Timeout from 127.0.0.1:8080"),
                   ("error",  "proxy", "AH00898: Error reading from remote server: connection timeout")],
    "high-error": [("error",  "core",  "AH00124: Request exceeded redirect limit"),
                   ("error",  "authn", "AH01797: client denied by server configuration")],
    "net-drop":   [("error",  "ssl",   "AH02042: SSL handshake failed: connection reset by peer"),
                   ("error",  "core",  "AH00569: request failed: error reading the headers")],
}
def make_error_line(mode, dt, user_ip, message, level="error", module="proxy"):
    day = MONTHS[dt.weekday() % 7]; mon = MONTHS[dt.month - 1]
    pid = _rng.randint(1000, 9999); port = _rng.randint(1024, 65535); us = dt.strftime("%f")
    return (f"[{day} {mon} {dt.day:02d} {dt.strftime('%H:%M:%S')}.{us} {dt.year}] "
            f"[{module}:{level}] [pid {pid}] [client {user_ip}:{port}] {message}")
def maybe_error_line(mode, dt, user_ip):
    prob = {"bau": 0.02, "burst": 0.05, "bottleneck": 0.20, "high-error": 0.30, "net-drop": 0.15}
    if _rng.random() > prob.get(mode, 0.02): return None
    level, module, msg = _rng.choice(ERROR_MESSAGES[mode])
    return make_error_line(mode, dt, user_ip, msg, level, module)

def make_spans(trace_id, mode, status, total_ms):
    spans = []; root_id = str(uuid.UUID(int=_rng.getrandbits(128)))
    spans.append({"span_id": root_id, "parent_span_id": None, "span_type": "http",
                  "duration_ms": total_ms, "status": "error" if status >= 500 else "success",
                  "error_message": f"HTTP {status}" if status >= 500 else None})
    auth_ms = int(total_ms * _rng.uniform(0.03, 0.10)); auth_id = str(uuid.UUID(int=_rng.getrandbits(128)))
    spans.append({"span_id": auth_id, "parent_span_id": root_id, "span_type": "auth",
                  "duration_ms": auth_ms, "status": "error" if status == 401 else "success",
                  "error_message": "Authentication failed" if status == 401 else None})
    db_ms = int(total_ms * _rng.uniform(0.25, 0.65)); db_id = str(uuid.UUID(int=_rng.getrandbits(128)))
    db_err = mode == "bottleneck" and _rng.random() < 0.15
    spans.append({"span_id": db_id, "parent_span_id": auth_id, "span_type": "db_query",
                  "duration_ms": db_ms, "status": "error" if db_err else "success",
                  "error_message": "DB connection timeout" if db_err else None})
    cache_ms = int(total_ms * _rng.uniform(0.01, 0.05)); cache_id = str(uuid.UUID(int=_rng.getrandbits(128)))
    spans.append({"span_id": cache_id, "parent_span_id": db_id, "span_type": "cache",
                  "duration_ms": cache_ms, "status": "success", "error_message": None})
    resp_ms = max(1, total_ms - auth_ms - db_ms - cache_ms); resp_id = str(uuid.UUID(int=_rng.getrandbits(128)))
    spans.append({"span_id": resp_id, "parent_span_id": root_id, "span_type": "response",
                  "duration_ms": resp_ms, "status": "success", "error_message": None})
    return spans

def make_metrics(mode, active_sessions, db_pool_max=100):
    r = METRIC_RANGES[mode]
    q_lo, q_hi = r["queue"]; db_lo, db_hi = r["db_pool_pct"]
    err_lo, err_hi = r["error_rate"]; p95_lo, p95_hi = r["p95"]
    db_used = int(_rng.uniform(db_lo, db_hi) / 100 * db_pool_max)
    p50 = int(_rng.uniform(p95_lo*0.4, p95_hi*0.6)); p95 = int(_rng.uniform(p95_lo, p95_hi))
    p99 = int(p95 * _rng.uniform(1.1, 1.4))
    return {"request_queue_depth": _rng.randint(q_lo, q_hi), "active_sessions": active_sessions,
            "db_connection_pool_used": db_used, "db_connection_pool_max": db_pool_max,
            "api_error_rate_pct": round(_rng.uniform(err_lo, err_hi), 2),
            "backend_response_p50_ms": p50, "backend_response_p95_ms": p95, "backend_response_p99_ms": p99,
            "auth_failures_per_min": _rng.randint(0, 20) if mode in ("high-error", "net-drop") else _rng.randint(0, 3),
            "active_bookings_per_min": _rng.randint(2, 30) if mode == "bau" else _rng.randint(0, 80)}

def poll_mode_file(current_mode):
    path = Path(MODE_FILE)
    if not path.exists(): return current_mode
    try:
        new_mode = path.read_text(encoding="utf-8").strip().lower()
        if new_mode in TRAFFIC_MODES and new_mode != current_mode:
            path.unlink(missing_ok=True); return new_mode
    except OSError: pass
    return current_mode

class LogFiles:
    def __init__(self, output_dir, buffer_lines=100):
        out = Path(output_dir)
        self._access = open(str(out/"apache_access.log"), "a", encoding="utf-8", buffering=8192)
        self._error  = open(str(out/"apache_error.log"),  "a", encoding="utf-8", buffering=8192)
        self._lines = 0; self._buffer_lines = buffer_lines; self._last_flush = time.monotonic()
    def write_access(self, line): self._access.write(line+"\n"); self._tick()
    def write_error(self, line):  self._error.write(line+"\n");  self._tick()
    def _tick(self):
        self._lines += 1; now = time.monotonic()
        if self._lines >= self._buffer_lines or (now - self._last_flush) >= 1.0:
            self._access.flush(); self._error.flush(); self._lines = 0; self._last_flush = now
    def close(self):
        self._access.flush(); self._access.close(); self._error.flush(); self._error.close()

def write_mode_change_notice(log_files, app_writer, old_mode, new_mode, hostname, trace_id):
    dt  = datetime.now(_tz)
    msg = f"BrokenBtBooked synthetic: traffic mode changed from '{old_mode}' to '{new_mode}'"
    notice = make_error_line(new_mode if new_mode in ERROR_MESSAGES else "bau",
                             dt, hostname, msg, level="notice", module="brokenbbooked")
    log_files.write_error(notice)
    app_writer.write_log(trace_id=trace_id, traffic_mode=new_mode, session_id="system",
        user_id=None, method="", path="", status=0, duration_ms=0,
        region="system", device_type="system", event_type="mode_change", request_id=trace_id)
    print(f"[BrokenBtBooked] Mode changed: {old_mode} → {new_mode}")

def _cruise_switch(log_files, app_writer, hostname):
    global _cruise_active_mode, _cruise_next_switch
    old = _cruise_active_mode
    choices = [m for m in CRUISE_MODES if m != old]
    weights = [CRUISE_WEIGHTS[CRUISE_MODES.index(m)] for m in choices]
    _cruise_active_mode = _rng.choices(choices, weights=weights, k=1)[0]
    interval = _rng.randint(CRUISE_MIN_SECS, CRUISE_MAX_SECS)
    _cruise_next_switch = time.monotonic() + interval
    tid = str(uuid.UUID(int=_rng.getrandbits(128)))
    write_mode_change_notice(log_files, app_writer, old, _cruise_active_mode, hostname, tid)
    print(f"[BrokenBtBooked] Cruise: {old} → {_cruise_active_mode} | next switch in {interval}s")

def run_stream(args, user_pool, log_files, app_writer, hostname):
    global _running, _current_mode, _cruise_active_mode, _cruise_next_switch
    eps = args.eps; jitter = args.jitter/100.0; duration = args.duration
    metrics_interval = args.metrics_interval; verbose = args.verbose
    start_time = time.monotonic()
    last_metrics = last_mode_poll = last_verbose = time.monotonic()
    event_count = 0
    if _current_mode == "cruise":
        _cruise_active_mode = _rng.choices(CRUISE_MODES, weights=CRUISE_WEIGHTS, k=1)[0]
        interval = _rng.randint(CRUISE_MIN_SECS, CRUISE_MAX_SECS)
        _cruise_next_switch = time.monotonic() + interval
        print(f"[BrokenBtBooked] Cruise: starting with '{_cruise_active_mode}' | first switch in {interval}s")
    tz_label   = "local" if _tz != timezone.utc else "UTC"
    mode_label = f"cruise (active: {_cruise_active_mode})" if _current_mode == "cruise" else _current_mode
    print(f"[BrokenBtBooked] Streaming in '{mode_label}' mode at ~{eps} EPS | timezone: {tz_label}")
    print(f"[BrokenBtBooked] Logs → {args.output_dir} | Change mode: echo '<mode>' > {MODE_FILE}")
    if duration > 0: print(f"[BrokenBtBooked] Duration: {duration}s ({duration//3600}h {(duration%3600)//60}m)")
    print(f"[BrokenBtBooked] Stop: Ctrl+C\n")
    while _running:
        now = time.monotonic()
        if duration > 0 and (now - start_time) >= duration:
            print(f"[BrokenBtBooked] Duration reached. Stopping."); break
        if now - last_mode_poll >= 5.0:
            new_mode = poll_mode_file(_current_mode)
            if new_mode != _current_mode:
                tid = str(uuid.UUID(int=_rng.getrandbits(128)))
                write_mode_change_notice(log_files, app_writer, _current_mode, new_mode, hostname, tid)
                _current_mode = new_mode
                if _current_mode == "cruise":
                    _cruise_active_mode = _rng.choices(CRUISE_MODES, weights=CRUISE_WEIGHTS, k=1)[0]
                    interval = _rng.randint(CRUISE_MIN_SECS, CRUISE_MAX_SECS)
                    _cruise_next_switch = now + interval
                    print(f"[BrokenBtBooked] Cruise: starting with '{_cruise_active_mode}' | first switch in {interval}s")
            last_mode_poll = now
        if _current_mode == "cruise" and now >= _cruise_next_switch:
            _cruise_switch(log_files, app_writer, hostname)
        effective_mode = _cruise_active_mode if _current_mode == "cruise" else _current_mode
        if now - last_metrics >= metrics_interval:
            active = max(100, int(len(user_pool) * EPS_MULTIPLIERS[effective_mode] * _rng.uniform(0.3, 0.9)))
            app_writer.write_metric(str(uuid.UUID(int=_rng.getrandbits(128))), effective_mode,
                                    make_metrics(effective_mode, active))
            last_metrics = now
        if verbose and (now - last_verbose) >= 10.0:
            mode_disp = f"cruise({_cruise_active_mode})" if _current_mode == "cruise" else _current_mode
            print(f"[BrokenBtBooked] mode={mode_disp} events={event_count} elapsed={now-start_time:.0f}s")
            last_verbose = now
        effective_eps = eps * EPS_MULTIPLIERS[effective_mode]
        tick_eps = max(1, effective_eps * (1.0 + _rng.uniform(-jitter, jitter)))
        user = _rng.choice(user_pool); dt = datetime.now(_tz)
        trace_id = str(uuid.UUID(int=_rng.getrandbits(128))); request_id = str(uuid.UUID(int=_rng.getrandbits(128)))
        line, method, path, status, latency_ms, event_type = make_access_line(user, effective_mode, dt, request_id)
        log_files.write_access(line)
        err_line = maybe_error_line(effective_mode, dt, user["ip"])
        if err_line: log_files.write_error(err_line)
        app_writer.write_log(trace_id=trace_id, traffic_mode=effective_mode,
            session_id=user["session_id"], user_id=user["user_id"],
            method=method, path=path, status=status, duration_ms=latency_ms,
            region=user["region"], device_type=user["device_type"],
            event_type=event_type, request_id=request_id)
        for span in make_spans(trace_id, effective_mode, status, latency_ms):
            app_writer.write_trace_span(trace_id=trace_id, traffic_mode=effective_mode, **span)
        event_count += 1; time.sleep(1.0 / tick_eps)

def run_batch(args, user_pool, log_files, app_writer, hostname):
    global _current_mode
    if _current_mode == "cruise":
        print("[BrokenBtBooked] Cruise mode is stream-only. Using 'bau' for batch."); _current_mode = "bau"
    if args.start and args.end:
        start_dt = datetime.fromisoformat(args.start).replace(tzinfo=_tz)
        end_dt   = datetime.fromisoformat(args.end).replace(tzinfo=_tz)
    else:
        end_dt = datetime.now(_tz); start_dt = end_dt - timedelta(hours=args.hours)
    total_seconds = (end_dt - start_dt).total_seconds(); total_events = int(total_seconds * args.eps)
    print(f"[BrokenBtBooked] Batch: {start_dt.isoformat()} → {end_dt.isoformat()} (~{total_events} events)")
    last_metrics_offset = 0.0
    for i in range(total_events):
        offset_sec = (total_seconds / total_events) * i; dt = start_dt + timedelta(seconds=offset_sec)
        trace_id = str(uuid.UUID(int=_rng.getrandbits(128))); request_id = str(uuid.UUID(int=_rng.getrandbits(128)))
        user = _rng.choice(user_pool)
        line, method, path, status, latency_ms, event_type = make_access_line(user, _current_mode, dt, request_id)
        log_files.write_access(line)
        err_line = maybe_error_line(_current_mode, dt, user["ip"])
        if err_line: log_files.write_error(err_line)
        app_writer.write_log(trace_id=trace_id, traffic_mode=_current_mode,
            session_id=user["session_id"], user_id=user["user_id"],
            method=method, path=path, status=status, duration_ms=latency_ms,
            region=user["region"], device_type=user["device_type"],
            event_type=event_type, request_id=request_id)
        for span in make_spans(trace_id, _current_mode, status, latency_ms):
            app_writer.write_trace_span(trace_id=trace_id, traffic_mode=_current_mode, **span)
        if offset_sec - last_metrics_offset >= args.metrics_interval:
            app_writer.write_metric(trace_id, _current_mode,
                make_metrics(_current_mode, max(100, int(len(user_pool)*_rng.uniform(0.3, 0.9)))))
            last_metrics_offset = offset_sec
    print(f"[BrokenBtBooked] Batch complete. {total_events} events written.")

def main():
    global _current_mode, _rng, _tz
    parser = build_parser(); args = parser.parse_args(); output_dir = args.output_dir
    if args.local_tz: _tz = datetime.now().astimezone().tzinfo
    run_silent_checks(output_dir)
    marker = Path(output_dir) / FIRST_RUN_MARKER
    if not marker.exists():
        run_visible_prechecks(output_dir)
        try: marker.touch()
        except OSError: pass
    hostname = get_confirmed_hostname(output_dir)
    if args.seed is not None: _rng.seed(args.seed); random.seed(args.seed)
    _current_mode = args.traffic_mode if args.traffic_mode else prompt_mode()
    tz_label = "local (" + datetime.now(_tz).strftime("%z") + ")" if args.local_tz else "UTC"
    print(f"\n[BrokenBtBooked] Starting — host: {hostname} | mode: {_current_mode} | tz: {tz_label} | output: {output_dir}")
    user_pool  = build_user_pool(size=2000, use_faker=args.realistic_names, names_file=args.names_file)
    log_files  = LogFiles(output_dir, buffer_lines=args.buffer_lines)
    app_writer = AppWriter(output_dir, APP_NAME, hostname, tz=_tz)
    try:
        if args.mode == "stream": run_stream(args, user_pool, log_files, app_writer, hostname)
        else: run_batch(args, user_pool, log_files, app_writer, hostname)
    finally:
        log_files.close(); app_writer.close()
        print("[BrokenBtBooked] Log files closed. Done.")

if __name__ == "__main__":
    main()
