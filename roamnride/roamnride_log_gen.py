#!/usr/bin/env python3
"""
roamnride_log_gen.py — Synthetic Log Generator for RoamNRide

RoamNRide: Solo Ride & Safety Companion
A mobile-first web app for solo riders. Features ride tracking,
emergency contacts, real-time check-ins, and overdue-ride alerts.
Hosted on Apache HTTP Server 2.4.x.

Generates three correlated log streams:
  - apache_access.log  : Apache 2.4.x Extended Combined Log Format
  - apache_error.log   : Apache 2.4.x error log format
  - app_access.log     : NDJSON — app logs, multi-span traces, app metrics

All log entries share the system hostname (auto-detected via socket.getfqdn())
for clean correlation with OS logs in Elastic.

Usage (Linux):
  python3 roamnride_log_gen.py                        # interactive mode menu
  python3 roamnride_log_gen.py --traffic-mode bau     # set mode at start
  python3 roamnride_log_gen.py --mode batch --hours 24
  python3 roamnride_log_gen.py --help

Change mode while running:
  echo "burst" > /tmp/roamnride_mode

Boot start (systemd):
  sudo systemctl enable roamnride-loggen
  sudo systemctl start roamnride-loggen

Pre-requisites:
  Python 3.8+
  Write access to output directory (default: /var/log/httpd/)
  Optional: faker>=18.0.0 (pip install faker) for --realistic-names

Arguments:
  --mode            batch | stream (default: stream)
  --traffic-mode    bau | burst | bottleneck | high-error | net-drop
  --output-dir      Log output directory (default: /var/log/httpd/)
  --hours           Hours of historical logs for batch mode (default: 24)
  --start           ISO-8601 start timestamp for batch mode
  --end             ISO-8601 end timestamp for batch mode
  --eps             Target events per second (default: 50)
  --jitter          EPS jitter percentage (default: 15)
  --duration        Stream duration in seconds; 0 = indefinite (default: 0)
  --seed            Integer seed for reproducible output
  --metrics-interval  App metrics scrape interval in seconds (default: 15)
  --realistic-names   Use faker for usernames if installed
  --buffer-lines    Flush buffer every N lines (default: 100)
  --verbose         Print status summary every 10 seconds

Tested on: Python 3.11, RHEL 9 / Ubuntu 22.04
"""

import argparse
import json
import math
import os
import random
import signal
import socket
import sys
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ---------------------------------------------------------------------------
# Bootstrap: shared module path
# ---------------------------------------------------------------------------
_SCRIPT_DIR = Path(__file__).resolve().parent
_SHARED_DIR = _SCRIPT_DIR.parent / "shared"
sys.path.insert(0, str(_SHARED_DIR))

from silent_check import run_silent_checks
from precheck import run_visible_prechecks
from hostname_check import get_confirmed_hostname
from app_writer import AppWriter

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
APP_NAME = "roamnride"
DEFAULT_OUTPUT_DIR = "/var/log/httpd/"
MODE_FILE = "/tmp/roamnride_mode"
FIRST_RUN_MARKER = ".roamnride_first_run_done"

TRAFFIC_MODES = ["bau", "burst", "bottleneck", "high-error", "net-drop"]

# HTTP status weight tables per traffic mode
STATUS_WEIGHTS = {
    "bau":         {200: 70, 201: 8, 204: 5, 301: 3, 304: 5, 400: 3, 401: 2, 403: 1, 404: 2, 500: 1},
    "burst":       {200: 68, 201: 8, 204: 4, 301: 2, 304: 4, 400: 4, 401: 3, 403: 1, 404: 3, 500: 2, 503: 1},
    "bottleneck":  {200: 50, 201: 5, 204: 3, 301: 1, 304: 2, 400: 3, 401: 2, 404: 2, 502: 15, 503: 10, 504: 7},
    "high-error":  {200: 40, 201: 5, 204: 2, 301: 1, 304: 2, 400: 15, 401: 10, 403: 8, 404: 7, 500: 8, 503: 2},
    "net-drop":    {200: 55, 201: 5, 204: 3, 301: 2, 304: 3, 400: 5, 401: 3, 404: 4, 499: 12, 500: 5, 503: 3},
}

# Latency ranges (ms) per mode: (min, max)
LATENCY_RANGES = {
    "bau":        (80,   300),
    "burst":      (100,  500),
    "bottleneck": (2000, 8000),
    "high-error": (200,  600),
    "net-drop":   (50,   3000),
}

# EPS multipliers per mode
EPS_MULTIPLIERS = {
    "bau":        1.0,
    "burst":      10.0,
    "bottleneck": 0.8,
    "high-error": 1.0,
    "net-drop":   0.5,
}

# Metric value ranges per mode
METRIC_RANGES = {
    "bau":        {"queue": (0, 10),   "db_pool_pct": (10, 35),  "error_rate": (0, 2),   "p95": (200, 350)},
    "burst":      {"queue": (50, 200), "db_pool_pct": (80, 100), "error_rate": (1, 4),   "p95": (300, 600)},
    "bottleneck": {"queue": (200, 500),"db_pool_pct": (95, 100), "error_rate": (5, 12),  "p95": (4000, 9000)},
    "high-error": {"queue": (10, 60),  "db_pool_pct": (30, 60),  "error_rate": (28, 45), "p95": (300, 700)},
    "net-drop":   {"queue": (5, 100),  "db_pool_pct": (20, 80),  "error_rate": (8, 25),  "p95": (500, 4000)},
}

# RoamNRide endpoints
ENDPOINTS = [
    ("GET",  "/",                          "static",    80),
    ("GET",  "/index.html",                "static",    30),
    ("GET",  "/login",                     "static",    60),
    ("POST", "/api/v1/auth/login",         "login",     80),
    ("POST", "/api/v1/auth/logout",        "login",     30),
    ("GET",  "/dashboard",                 "static",    120),
    ("GET",  "/rides/plan",                "static",    70),
    ("GET",  "/api/v1/rides",              "ride_start",60),
    ("POST", "/api/v1/rides",              "ride_start",50),
    ("GET",  "/api/v1/rides/{id}",         "ride_start",70),
    ("PUT",  "/api/v1/rides/{id}",         "ride_start",30),
    ("POST", "/api/v1/rides/{id}/checkin", "checkin",   90),
    ("GET",  "/api/v1/rides/{id}/status",  "checkin",   80),
    ("DELETE","/api/v1/rides/{id}",        "ride_end",  20),
    ("GET",  "/profile",                   "static",    40),
    ("GET",  "/api/v1/riders/{id}",        "login",     50),
    ("PUT",  "/api/v1/riders/{id}",        "login",     20),
    ("GET",  "/contacts",                  "static",    30),
    ("GET",  "/api/v1/contacts",           "login",     40),
    ("POST", "/api/v1/contacts",           "login",     15),
    ("GET",  "/api/v1/alerts",             "alert",     25),
    ("POST", "/api/v1/alerts/dispatch",    "alert",     10),
    ("GET",  "/assets/app.js",             "static",    100),
    ("GET",  "/assets/style.css",          "static",    100),
    ("GET",  "/assets/logo.png",           "static",    80),
    ("GET",  "/favicon.ico",               "static",    50),
]

USER_AGENTS = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; Samsung Galaxy S23) AppleWebKit/537.36 Chrome/119.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 12; OnePlus 9) AppleWebKit/537.36 Chrome/118.0.0.0 Mobile Safari/537.36",
    "RoamNRide-App/3.2.1 (Android 14; Pixel 8)",
    "RoamNRide-App/3.2.1 (iOS 17.0; iPhone15,3)",
]

REGIONS = {
    "apac":  ["103.21.", "103.22.", "14.139.", "182.72.", "49.36."],
    "emea":  ["185.76.", "194.165.", "5.9.", "46.182.", "81.17."],
    "amer":  ["104.21.", "172.67.", "35.153.", "52.90.", "23.22."],
    "india": ["122.161.", "117.195.", "103.4.", "49.248.", "106.51."],
}

MONTHS = ["Jan","Feb","Mar","Apr","May","Jun",
           "Jul","Aug","Sep","Oct","Nov","Dec"]

# ---------------------------------------------------------------------------
# Globals
# ---------------------------------------------------------------------------
_running = True
_current_mode = "bau"
_rng = random.Random()


def _handle_sigint(sig, frame):
    global _running
    print("\n[RoamNRide] Shutting down gracefully...")
    _running = False


signal.signal(signal.SIGINT, _handle_sigint)


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------
def build_parser():
    p = argparse.ArgumentParser(
        prog="roamnride_log_gen.py",
        description="RoamNRide Synthetic Log Generator — Solo Ride & Safety Companion",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--mode", choices=["batch", "stream"], default="stream",
                   help="batch: historical logs | stream: live continuous (default: stream)")
    p.add_argument("--traffic-mode", choices=TRAFFIC_MODES, default=None,
                   help="Traffic simulation mode (default: interactive menu)")
    p.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR,
                   help=f"Log output directory (default: {DEFAULT_OUTPUT_DIR})")
    p.add_argument("--hours", type=int, default=24,
                   help="Hours of historical logs for batch mode (default: 24)")
    p.add_argument("--start", default=None,
                   help="ISO-8601 start timestamp for batch mode")
    p.add_argument("--end", default=None,
                   help="ISO-8601 end timestamp for batch mode")
    p.add_argument("--eps", type=float, default=50.0,
                   help="Target events per second (default: 50)")
    p.add_argument("--jitter", type=float, default=15.0,
                   help="EPS jitter percentage (default: 15)")
    p.add_argument("--duration", type=int, default=0,
                   help="Stream duration in seconds; 0 = indefinite (default: 0)")
    p.add_argument("--seed", type=int, default=None,
                   help="Integer seed for reproducible output")
    p.add_argument("--metrics-interval", type=int, default=15,
                   help="App metrics scrape interval in seconds (default: 15)")
    p.add_argument("--realistic-names", action="store_true",
                   help="Use faker for usernames if installed (optional)")
    p.add_argument("--buffer-lines", type=int, default=100,
                   help="Flush buffer every N lines (default: 100)")
    p.add_argument("--verbose", action="store_true",
                   help="Print status summary every 10 seconds")
    return p


# ---------------------------------------------------------------------------
# Interactive mode menu
# ---------------------------------------------------------------------------
def prompt_mode():
    print()
    print("  Select traffic mode:")
    for i, m in enumerate(TRAFFIC_MODES, 1):
        default = "  (default)" if m == "bau" else ""
        print(f"    {i}. {m}{default}")
    print()
    try:
        choice = input("  Enter number [1]: ").strip()
    except (EOFError, KeyboardInterrupt):
        return "bau"
    if not choice:
        return "bau"
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(TRAFFIC_MODES):
            return TRAFFIC_MODES[idx]
    except ValueError:
        pass
    print("  Invalid choice — defaulting to bau")
    return "bau"


# ---------------------------------------------------------------------------
# User pool
# ---------------------------------------------------------------------------
def build_user_pool(size=2000, use_faker=False):
    faker = None
    if use_faker:
        try:
            from faker import Faker
            faker = Faker()
        except ImportError:
            pass

    region_names = list(REGIONS.keys())
    pool = []
    for _ in range(size):
        region = _rng.choice(region_names)
        prefix = _rng.choice(REGIONS[region])
        ip = prefix + str(_rng.randint(1, 254)) + "." + str(_rng.randint(1, 254))
        username = faker.user_name() if faker else f"rider_{_rng.randint(10000, 99999)}"
        pool.append({
            "session_id": str(uuid.UUID(int=_rng.getrandbits(128))),
            "user_id": str(uuid.UUID(int=_rng.getrandbits(128))),
            "username": username,
            "ip": ip,
            "region": region,
            "device_type": _rng.choice(["mobile", "mobile", "mobile", "desktop"]),
        })
    return pool


# ---------------------------------------------------------------------------
# Timestamp helpers
# ---------------------------------------------------------------------------
def _apache_ts(dt):
    """Format datetime as Apache CLF timestamp."""
    return dt.strftime(f"[%d/{MONTHS[dt.month-1]}/%Y:%H:%M:%S +0000]")


def _apache_error_ts(dt):
    return dt.strftime(f"{MONTHS[dt.weekday()]} {MONTHS[dt.month-1]} %d %H:%M:%S.%f %Y")


# ---------------------------------------------------------------------------
# Log line generators
# ---------------------------------------------------------------------------
def _pick_weighted(weight_dict):
    keys = list(weight_dict.keys())
    weights = list(weight_dict.values())
    return _rng.choices(keys, weights=weights, k=1)[0]


def _pick_endpoint():
    weights = [e[3] for e in ENDPOINTS]
    idx = _rng.choices(range(len(ENDPOINTS)), weights=weights, k=1)[0]
    method, path, event_type, _ = ENDPOINTS[idx]
    if "{id}" in path:
        path = path.replace("{id}", str(_rng.randint(10000, 99999)))
    return method, path, event_type


def _latency_us(mode):
    lo, hi = LATENCY_RANGES[mode]
    ms = _rng.uniform(lo, hi)
    return int(ms * 1000), int(ms)


def make_access_line(user, mode, dt, request_id):
    method, path, event_type = _pick_endpoint()
    status = _pick_weighted(STATUS_WEIGHTS[mode])
    latency_us, latency_ms = _latency_us(mode)
    bytes_sent = _rng.randint(200, 15000) if status not in (204, 304, 499) else 0
    bytes_str = str(bytes_sent) if bytes_sent > 0 else "-"
    referer = f"https://roamnride.app{_rng.choice(["/dashboard","/login","/rides/plan","-"])}" if _rng.random() > 0.4 else "-"
    ua = _rng.choice(USER_AGENTS)
    ts = _apache_ts(dt)
    username = user["username"] if status not in (401, 403) else "-"
    line = (f'{user["ip"]} - {username} {ts} "{method} {path} HTTP/1.1" '
            f'{status} {bytes_str} "{referer}" "{ua}" {latency_us} "{request_id}"')
    return line, method, path, status, latency_ms, event_type


def make_error_line(mode, dt, user_ip, message, level="error", module="proxy"):
    day = MONTHS[dt.weekday() % 7]
    mon = MONTHS[dt.month - 1]
    pid = _rng.randint(1000, 9999)
    port = _rng.randint(1024, 65535)
    us = dt.strftime("%f")
    return (f"[{day} {mon} {dt.day:02d} {dt.strftime('%H:%M:%S')}.{us} {dt.year}] "
            f"[{module}:{level}] [pid {pid}] [client {user_ip}:{port}] {message}")


ERROR_MESSAGES = {
    "bau":        [("notice", "core",  "mod_rewrite: rewriting /rides/plan to /index.html"),
                   ("info",   "proxy", "connected to 127.0.0.1:8080"),
                   ("notice", "ssl",   "TLSv1.3 handshake complete")],
    "burst":      [("warn",   "proxy", "no spare servers available; waiting for connection slot"),
                   ("notice", "mpm",   "worker process slots near capacity")],
    "bottleneck": [("error",  "proxy", "AH01114: HTTP: failed to make connection to backend: 127.0.0.1"),
                   ("error",  "proxy", "AH00898: Error reading from remote server: connection timeout"),
                   ("crit",   "proxy", "AH01107: proxy: 504 Gateway Timeout from 127.0.0.1:8080")],
    "high-error": [("error",  "core",  "AH00124: Request exceeded the limit of 10 internal redirects"),
                   ("error",  "authn", "AH01797: client denied by server configuration"),
                   ("warn",   "ssl",   "AH02042: rejecting client initiated renegotiation")],
    "net-drop":   [("error",  "ssl",   "AH02042: SSL handshake failed: connection reset by peer"),
                   ("error",  "core",  "AH00569: request failed: error reading the headers"),
                   ("warn",   "proxy", "AH01106: no backend available: retrying")],
}


def maybe_error_line(mode, dt, user_ip):
    """Probabilistically emit an error log line."""
    prob = {"bau": 0.02, "burst": 0.05, "bottleneck": 0.20,
            "high-error": 0.30, "net-drop": 0.15}
    if _rng.random() > prob.get(mode, 0.02):
        return None
    level, module, msg = _rng.choice(ERROR_MESSAGES[mode])
    return make_error_line(mode, dt, user_ip, msg, level, module)


# ---------------------------------------------------------------------------
# Span generation
# ---------------------------------------------------------------------------
def make_spans(trace_id, mode, status, total_ms):
    spans = []
    root_id = str(uuid.UUID(int=_rng.getrandbits(128)))

    # http span (root)
    spans.append({
        "span_id": root_id,
        "parent_span_id": None,
        "span_type": "http",
        "duration_ms": total_ms,
        "status": "error" if status >= 500 else "success",
        "error_message": f"HTTP {status}" if status >= 500 else None
    })

    # auth span
    auth_ms = int(total_ms * _rng.uniform(0.03, 0.10))
    auth_id = str(uuid.UUID(int=_rng.getrandbits(128)))
    spans.append({
        "span_id": auth_id,
        "parent_span_id": root_id,
        "span_type": "auth",
        "duration_ms": auth_ms,
        "status": "error" if status == 401 else "success",
        "error_message": "Authentication failed" if status == 401 else None
    })

    # db_query span
    db_ms = int(total_ms * _rng.uniform(0.20, 0.60))
    db_id = str(uuid.UUID(int=_rng.getrandbits(128)))
    db_error = mode == "bottleneck" and _rng.random() < 0.15
    spans.append({
        "span_id": db_id,
        "parent_span_id": auth_id,
        "span_type": "db_query",
        "duration_ms": db_ms,
        "status": "error" if db_error else "success",
        "error_message": "DB connection timeout" if db_error else None
    })

    # cache span
    cache_ms = int(total_ms * _rng.uniform(0.01, 0.05))
    cache_id = str(uuid.UUID(int=_rng.getrandbits(128)))
    spans.append({
        "span_id": cache_id,
        "parent_span_id": db_id,
        "span_type": "cache",
        "duration_ms": cache_ms,
        "status": "success",
        "error_message": None
    })

    # response span
    resp_ms = max(1, total_ms - auth_ms - db_ms - cache_ms)
    resp_id = str(uuid.UUID(int=_rng.getrandbits(128)))
    spans.append({
        "span_id": resp_id,
        "parent_span_id": root_id,
        "span_type": "response",
        "duration_ms": resp_ms,
        "status": "success",
        "error_message": None
    })

    return spans


# ---------------------------------------------------------------------------
# Metrics generation
# ---------------------------------------------------------------------------
def make_metrics(mode, active_sessions, db_pool_max=100):
    r = METRIC_RANGES[mode]
    q_lo, q_hi = r["queue"]
    db_lo, db_hi = r["db_pool_pct"]
    err_lo, err_hi = r["error_rate"]
    p95_lo, p95_hi = r["p95"]

    db_used = int(_rng.uniform(db_lo, db_hi) / 100 * db_pool_max)
    p50 = int(_rng.uniform(p95_lo * 0.4, p95_hi * 0.6))
    p95 = int(_rng.uniform(p95_lo, p95_hi))
    p99 = int(p95 * _rng.uniform(1.1, 1.4))

    return {
        "request_queue_depth":   _rng.randint(q_lo, q_hi),
        "active_sessions":       active_sessions,
        "db_connection_pool_used": db_used,
        "db_connection_pool_max":  db_pool_max,
        "api_error_rate_pct":    round(_rng.uniform(err_lo, err_hi), 2),
        "backend_response_p50_ms": p50,
        "backend_response_p95_ms": p95,
        "backend_response_p99_ms": p99,
        "auth_failures_per_min": _rng.randint(0, 20) if mode in ("high-error", "net-drop") else _rng.randint(0, 3),
        "active_checkins_per_min": _rng.randint(5, 50) if mode == "bau" else _rng.randint(0, 100),
    }


# ---------------------------------------------------------------------------
# Mode file poller (runtime mode switching)
# ---------------------------------------------------------------------------
def poll_mode_file(current_mode):
    path = Path(MODE_FILE)
    if not path.exists():
        return current_mode
    try:
        new_mode = path.read_text(encoding="utf-8").strip().lower()
        if new_mode in TRAFFIC_MODES and new_mode != current_mode:
            path.unlink(missing_ok=True)
            return new_mode
    except OSError:
        pass
    return current_mode


# ---------------------------------------------------------------------------
# File writers
# ---------------------------------------------------------------------------
class LogFiles:
    def __init__(self, output_dir, buffer_lines=100):
        out = Path(output_dir)
        self._access = open(str(out / "apache_access.log"), "a", encoding="utf-8", buffering=8192)
        self._error  = open(str(out / "apache_error.log"),  "a", encoding="utf-8", buffering=8192)
        self._lines = 0
        self._buffer_lines = buffer_lines
        self._last_flush = time.monotonic()

    def write_access(self, line):
        self._access.write(line + "\n")
        self._tick()

    def write_error(self, line):
        self._error.write(line + "\n")
        self._tick()

    def _tick(self):
        self._lines += 1
        now = time.monotonic()
        if self._lines >= self._buffer_lines or (now - self._last_flush) >= 1.0:
            self._access.flush()
            self._error.flush()
            self._lines = 0
            self._last_flush = now

    def close(self):
        self._access.flush(); self._access.close()
        self._error.flush();  self._error.close()


# ---------------------------------------------------------------------------
# Mode change notice
# ---------------------------------------------------------------------------
def write_mode_change_notice(log_files, app_writer, old_mode, new_mode, hostname, trace_id):
    dt = datetime.now(timezone.utc)
    msg = f"RoamNRide synthetic log generator: traffic mode changed from '{old_mode}' to '{new_mode}'"
    notice = make_error_line(new_mode, dt, hostname, msg, level="notice", module="roamnride")
    log_files.write_error(notice)
    app_writer.write_log(
        trace_id=trace_id, traffic_mode=new_mode,
        session_id="system", user_id=None,
        method="", path="", status=0,
        duration_ms=0, region="system",
        device_type="system", event_type="mode_change",
        request_id=trace_id
    )
    print(f"[RoamNRide] Mode changed: {old_mode} → {new_mode}")


# ---------------------------------------------------------------------------
# Main generation loops
# ---------------------------------------------------------------------------
def run_stream(args, user_pool, log_files, app_writer, hostname):
    global _running, _current_mode

    eps = args.eps
    jitter = args.jitter / 100.0
    duration = args.duration
    metrics_interval = args.metrics_interval
    verbose = args.verbose

    start_time = time.monotonic()
    last_metrics = time.monotonic()
    last_mode_poll = time.monotonic()
    last_verbose = time.monotonic()
    event_count = 0

    print(f"[RoamNRide] Streaming in '{_current_mode}' mode at ~{eps} EPS")
    print(f"[RoamNRide] Logs → {args.output_dir}")
    print(f"[RoamNRide] Change mode: echo '<mode>' > {MODE_FILE}")
    print(f"[RoamNRide] Stop: Ctrl+C\n")

    while _running:
        now = time.monotonic()

        # Duration check
        if duration > 0 and (now - start_time) >= duration:
            print(f"[RoamNRide] Duration reached ({duration}s). Stopping.")
            break

        # Poll mode file every 5 seconds
        if now - last_mode_poll >= 5.0:
            new_mode = poll_mode_file(_current_mode)
            if new_mode != _current_mode:
                trace_id = str(uuid.UUID(int=_rng.getrandbits(128)))
                write_mode_change_notice(log_files, app_writer, _current_mode, new_mode, hostname, trace_id)
                _current_mode = new_mode
            last_mode_poll = now

        # Emit metrics on interval
        if now - last_metrics >= metrics_interval:
            active = max(100, int(len(user_pool) * EPS_MULTIPLIERS[_current_mode] * _rng.uniform(0.3, 0.9)))
            metrics = make_metrics(_current_mode, active)
            trace_id = str(uuid.UUID(int=_rng.getrandbits(128)))
            app_writer.write_metric(trace_id, _current_mode, metrics)
            last_metrics = now

        # Verbose status
        if verbose and (now - last_verbose) >= 10.0:
            elapsed = now - start_time
            print(f"[RoamNRide] mode={_current_mode} events={event_count} elapsed={elapsed:.0f}s")
            last_verbose = now

        # Generate events for this tick
        effective_eps = eps * EPS_MULTIPLIERS[_current_mode]
        jitter_factor = 1.0 + _rng.uniform(-jitter, jitter)
        tick_eps = max(1, effective_eps * jitter_factor)
        sleep_per_event = 1.0 / tick_eps

        user = _rng.choice(user_pool)
        dt = datetime.now(timezone.utc)
        trace_id = str(uuid.UUID(int=_rng.getrandbits(128)))
        request_id = str(uuid.UUID(int=_rng.getrandbits(128)))

        line, method, path, status, latency_ms, event_type = make_access_line(
            user, _current_mode, dt, request_id
        )
        log_files.write_access(line)

        err_line = maybe_error_line(_current_mode, dt, user["ip"])
        if err_line:
            log_files.write_error(err_line)

        app_writer.write_log(
            trace_id=trace_id, traffic_mode=_current_mode,
            session_id=user["session_id"], user_id=user["user_id"],
            method=method, path=path, status=status,
            duration_ms=latency_ms, region=user["region"],
            device_type=user["device_type"], event_type=event_type,
            request_id=request_id
        )

        spans = make_spans(trace_id, _current_mode, status, latency_ms)
        for span in spans:
            app_writer.write_trace_span(
                trace_id=trace_id, traffic_mode=_current_mode,
                **span
            )

        event_count += 1
        time.sleep(sleep_per_event)


def run_batch(args, user_pool, log_files, app_writer, hostname):
    global _current_mode

    if args.start and args.end:
        start_dt = datetime.fromisoformat(args.start).replace(tzinfo=timezone.utc)
        end_dt   = datetime.fromisoformat(args.end).replace(tzinfo=timezone.utc)
    else:
        end_dt   = datetime.now(timezone.utc)
        start_dt = end_dt - timedelta(hours=args.hours)

    total_seconds = (end_dt - start_dt).total_seconds()
    total_events  = int(total_seconds * args.eps)

    print(f"[RoamNRide] Batch mode: {start_dt.isoformat()} → {end_dt.isoformat()}")
    print(f"[RoamNRide] Generating ~{total_events} events...")

    metrics_interval = args.metrics_interval
    last_metrics_offset = 0.0

    for i in range(total_events):
        offset_sec = (total_seconds / total_events) * i
        dt = start_dt + timedelta(seconds=offset_sec)
        trace_id = str(uuid.UUID(int=_rng.getrandbits(128)))
        request_id = str(uuid.UUID(int=_rng.getrandbits(128)))
        user = _rng.choice(user_pool)

        line, method, path, status, latency_ms, event_type = make_access_line(
            user, _current_mode, dt, request_id
        )
        log_files.write_access(line)

        err_line = maybe_error_line(_current_mode, dt, user["ip"])
        if err_line:
            log_files.write_error(err_line)

        app_writer.write_log(
            trace_id=trace_id, traffic_mode=_current_mode,
            session_id=user["session_id"], user_id=user["user_id"],
            method=method, path=path, status=status,
            duration_ms=latency_ms, region=user["region"],
            device_type=user["device_type"], event_type=event_type,
            request_id=request_id
        )

        spans = make_spans(trace_id, _current_mode, status, latency_ms)
        for span in spans:
            app_writer.write_trace_span(
                trace_id=trace_id, traffic_mode=_current_mode,
                **span
            )

        if offset_sec - last_metrics_offset >= metrics_interval:
            active = max(100, int(len(user_pool) * _rng.uniform(0.3, 0.9)))
            metrics = make_metrics(_current_mode, active)
            app_writer.write_metric(trace_id, _current_mode, metrics)
            last_metrics_offset = offset_sec

    print(f"[RoamNRide] Batch complete. {total_events} events written.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    global _current_mode, _rng

    parser = build_parser()
    args = parser.parse_args()

    output_dir = args.output_dir

    # Silent checks first (every run)
    run_silent_checks(output_dir)

    # Visible pre-check on first run
    marker = Path(output_dir) / FIRST_RUN_MARKER
    if not marker.exists():
        run_visible_prechecks(output_dir)
        try:
            marker.touch()
        except OSError:
            pass

    # Hostname check
    hostname = get_confirmed_hostname(output_dir)

    # Seed
    if args.seed is not None:
        _rng.seed(args.seed)
        random.seed(args.seed)

    # Traffic mode
    if args.traffic_mode:
        _current_mode = args.traffic_mode
    else:
        _current_mode = prompt_mode()

    print(f"\n[RoamNRide] Starting — host: {hostname} | mode: {_current_mode} | output: {output_dir}")

    # Build user pool
    user_pool = build_user_pool(size=2000, use_faker=args.realistic_names)

    # Open log files
    log_files = LogFiles(output_dir, buffer_lines=args.buffer_lines)
    app_writer = AppWriter(output_dir, APP_NAME, hostname)

    try:
        if args.mode == "stream":
            run_stream(args, user_pool, log_files, app_writer, hostname)
        else:
            run_batch(args, user_pool, log_files, app_writer, hostname)
    finally:
        log_files.close()
        app_writer.close()
        print("[RoamNRide] Log files closed. Done.")


if __name__ == "__main__":
    main()
