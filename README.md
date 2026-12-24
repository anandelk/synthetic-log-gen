# synthetic-log-gen

![Version](https://img.shields.io/badge/version-1.0.0-blue) ![Python](https://img.shields.io/badge/python-3.8%2B-blue) ![Platform](https://img.shields.io/badge/platform-Linux-lightgrey)

## What is this?

`synthetic-log-gen` is a Python-based synthetic log, trace, and metric generator designed for **Elastic SIEM testing and detection rule development**. It simulates realistic Apache HTTP Server traffic across three fictional web applications, producing correlated log streams that behave like a real production environment — complete with traffic spikes, backend failures, auth errors, and network drops.

### Core software simulated

- **Apache HTTP Server 2.4.x** — access logs and error logs in native Apache format
- **Application backend** — NDJSON unified log stream covering app events, distributed traces, and metrics

### Log types generated

| Log type | File | Format | Description |
|----------|------|--------|-------------|
| **Access log** | `apache_access.log` | Apache Extended Combined | Every HTTP request with method, path, status, response size, latency (`%D`), referer, user-agent, and `X-Request-Id` |
| **Error log** | `apache_error.log` | Apache 2.4.x error format | Warnings, errors, and critical messages from Apache modules (proxy, ssl, authn, mpm, core) |
| **App log** | `app_access.log` | NDJSON (`type: log`) | Application-level request events — user, session, region, device type, event type |
| **Trace spans** | `app_access.log` | NDJSON (`type: trace`) | Multi-span distributed traces: `http → auth → db_query → cache → response`, linked by `trace_id` / `span_id` / `parent_span_id` |
| **App metrics** | `app_access.log` | NDJSON (`type: metric`) | Application-layer metrics: request queue depth, DB connection pool usage, API error rate, response time percentiles (p50/p95/p99), auth failures, and one app-specific KPI |

> App logs, traces, and metrics all share the same `app_access.log` file. The `type` field (`log` / `trace` / `metric`) lets Logstash route them to separate indices or pipelines.

### Why use this?

- Build and validate **Elastic detection rules** against realistic log patterns without needing a live application
- Test **CCS / CCR cross-cluster correlation** — all entries use the system's real FQDN (`socket.getfqdn()`), so they join cleanly with OS logs ingested by Elastic Agent on a separate cluster
- Simulate **five distinct traffic scenarios** (normal, spike, bottleneck, high-error, network drop) and switch between them at runtime without restarting
- Generate **historical batch logs** for populating dashboards and testing time-based detection rules
- Keep synthetic data identifiable with a `synthetic: true` field in every `app_access.log` record

---

## Applications

| App | Business | Mode file | App-specific metric |
|-----|----------|-----------|---------------------|
| **RoamNRide** | Solo Ride & Safety Companion | `/tmp/roamnride_mode` | `active_checkins_per_min` |
| **BrokenBtBooked** | Budget Travel & Hostel Booking | `/tmp/brokenbbooked_mode` | `active_bookings_per_min` |
| **FixWthMe** | On-demand Home Repair & Handyman | `/tmp/fixwthme_mode` | `active_jobs_per_min` |

---

## Repository layout

```
synthetic-log-gen/
├── launcher.py                      # Script initiator — start here
├── VERSION                          # Current version
├── roamnride/
│   └── roamnride_log_gen.py
├── brokenbbooked/
│   └── brokenbbooked_log_gen.py
├── fixwthme/
│   └── fixwthme_log_gen.py
└── shared/
    ├── __init__.py
    ├── version.py                   # VERSION constant
    ├── precheck.py                  # Visible first-run checks
    ├── silent_check.py              # Hidden every-run checks (~50ms)
    ├── hostname_check.py            # FQDN detection and caching
    └── app_writer.py                # Unified NDJSON writer
```

---

## Prerequisites

- **Python 3.8+** (standard library only; no pip install required for core functionality)
- **Linux only**: RHEL, AlmaLinux, Amazon Linux, Debian, Ubuntu
- **Write access** to the output directory (default: `/var/log/httpd/`)
- **Optional**: `faker>=18.0.0` for `--realistic-names`
  ```bash
  pip install faker
  ```

---

## Hostname setup

All three scripts auto-detect the hostname via `socket.getfqdn()` — no manual flag.

On **first run**, the script prints the detected hostname and asks you to confirm:

```
[synthetic-log-gen] Detected hostname: app01.example.internal
Is this correct? This hostname will appear in all synthetic log entries. [y/N]: y
```

- If you confirm, the hostname is cached in `<output_dir>/.synthetic_hostname`.
- If you decline, the script exits with `hostnamectl` instructions for fixing the hostname.
- On every subsequent run, the cached hostname is compared to the current FQDN. If they differ (e.g. after a VM clone or rename), the script halts with a clear error.

This ensures App logs and OS logs always share the same `host.name` value — required for Elastic CCS cross-cluster detection rules.

---

## Quick start

### Using the launcher (recommended)

```bash
python3 launcher.py
python3 launcher.py --version
python3 launcher.py --help
```

The launcher provides two interactive menus: application selection, then traffic mode selection.

```
========================================
  synthetic-log-gen — Application Launcher
  v1.0.0
========================================

  Select an application to run:

    1. roamnride       — Solo Ride & Safety Companion
    2. brokenbbooked   — Budget Travel & Hostel Booking
    3. fixwthme        — On-demand Home Repair & Handyman Booking

  Enter number [1]: 1

  Select traffic mode:

    1. bau          (default)
    2. burst
    3. bottleneck
    4. high-error
    5. net-drop

  Enter number [1]: 2

[Launcher] Starting roamnride in burst mode...
```

### Launcher flags

```bash
# Show version
python3 launcher.py --version

# Skip app menu
python3 launcher.py --app roamnride

# Skip both menus
python3 launcher.py --app roamnride --traffic-mode bau

# Pass extra flags through to the script
python3 launcher.py --app brokenbbooked --traffic-mode burst --local-tz --verbose

# Run for a fixed duration (seconds)
python3 launcher.py --app roamnride --traffic-mode bau --duration 1800   # 30 min
python3 launcher.py --app roamnride --traffic-mode bau --duration 3600   # 1 hour
python3 launcher.py --app roamnride --traffic-mode bau --duration 86400  # 24 hours

# Batch mode via launcher
python3 launcher.py --app fixwthme --mode batch --hours 12
```

### Direct script execution

```bash
python3 roamnride/roamnride_log_gen.py --help
python3 roamnride/roamnride_log_gen.py --version
python3 roamnride/roamnride_log_gen.py --traffic-mode bau
python3 roamnride/roamnride_log_gen.py --local-tz
python3 roamnride/roamnride_log_gen.py --mode batch --hours 24
```

---

## Traffic modes

| Mode | Description | EPS multiplier | Typical latency |
|------|-------------|----------------|-----------------|
| `bau` | Business as usual — normal traffic | 1× | 80–400 ms |
| `burst` | Traffic spike — 10× normal load | 10× | 100–600 ms |
| `bottleneck` | Backend overload — 502/503/504 surge | 0.8× | 2–9 s |
| `high-error` | Auth and input errors dominate | 1× | 200–800 ms |
| `net-drop` | Network drops — 499 client disconnects | 0.5× | 50 ms – 4 s |

### Runtime mode switching

Change mode while the script is running — no restart required:

```bash
echo "burst"       > /tmp/roamnride_mode
echo "bottleneck"  > /tmp/brokenbbooked_mode
echo "high-error"  > /tmp/fixwthme_mode
```

The script polls the mode file every 5 seconds. A mode change writes a `notice`-level Apache error log entry and a `mode_change` app log entry for visibility in the log stream.

---

## Output files

All files are written to `--output-dir` (default: `/var/log/httpd/`).

| File | Format | Description |
|------|--------|-------------|
| `apache_access.log` | Apache Extended Combined | HTTP access log with `%D` latency and `X-Request-Id` |
| `apache_error.log` | Apache 2.4.x error format | Errors, warnings, notices |
| `app_access.log` | NDJSON | App logs, traces, and metrics — `type` field differentiates |

### Apache access log format

```
%h %l %u %t "%r" %>s %b "%{Referer}i" "%{User-Agent}i" %D "%{X-Request-Id}o"
```

Example:
```
103.21.45.12 - rider_82341 [24/Dec/2026:08:15:22 +0000] "POST /api/v1/rides HTTP/1.1" 201 1842 "https://roamnride.app/dashboard" "RoamNRide-App/3.2.1 (Android 14; Pixel 8)" 134000 "a3f1c2d4-..."
```

### Apache error log format

```
[Day Mon DD HH:MM:SS.usec YYYY] [module:level] [pid PID] [client IP:port] message
```

### app_access.log — NDJSON schema

All records include:

| Field | Type | Description |
|-------|------|-------------|
| `type` | string | `log` \| `trace` \| `metric` |
| `hostname` | string | System FQDN — matches OS log `host.name` |
| `app` | string | `roamnride` \| `brokenbbooked` \| `fixwthme` |
| `timestamp` | string | ISO-8601 with timezone offset |
| `trace_id` | string | UUID — links log + trace spans + metric for one request |
| `traffic_mode` | string | Current traffic mode at time of event |
| `synthetic` | boolean | Always `true` — use for data stream filtering |

**type: log** additional fields: `session_id`, `user_id`, `method`, `path`, `status`, `duration_ms`, `region`, `device_type`, `event_type`, `request_id`

**type: trace** additional fields: `span_id`, `parent_span_id`, `span_type` (`http`→`auth`→`db_query`→`cache`→`response`), `duration_ms`, `status`, `error_message`

**type: metric** additional fields: `request_queue_depth`, `active_sessions`, `db_connection_pool_used`, `db_connection_pool_max`, `api_error_rate_pct`, `backend_response_p50_ms`, `backend_response_p95_ms`, `backend_response_p99_ms`, `auth_failures_per_min`, plus one app-specific metric

> **Note on metrics scope**: Only application-layer metrics are emitted. Host-level metrics (CPU %, memory %) are intentionally excluded — those are owned by Elastic Agent on the OS cluster. This avoids false-positive detections from synthetic load not matching actual host resource usage.

---

## CLI flag reference

| Flag | Default | Description |
|------|---------|-------------|
| `--version` | — | Print version and exit |
| `--mode` | `stream` | `stream` = real-time, `batch` = generate historical logs |
| `--traffic-mode` | interactive | `bau` \| `burst` \| `bottleneck` \| `high-error` \| `net-drop` |
| `--output-dir` | `/var/log/httpd/` | Directory for log output |
| `--hours` | `24` | Hours of historical logs (batch mode) |
| `--start` | — | ISO-8601 start timestamp (batch mode) |
| `--end` | — | ISO-8601 end timestamp (batch mode) |
| `--eps` | `50` | Target events per second |
| `--jitter` | `15` | EPS jitter percentage |
| `--duration` | `0` | Stream duration in **seconds**; `0` = indefinite. `1800`=30 min, `3600`=1 hr, `86400`=24 hr, `604800`=7 days |
| `--seed` | — | Integer seed for reproducible output |
| `--metrics-interval` | `15` | App metrics scrape interval in seconds |
| `--realistic-names` | off | Use `faker` for usernames (requires `pip install faker`) |
| `--buffer-lines` | `100` | Flush write buffer every N lines |
| `--local-tz` | off | Use system local timezone; default is UTC (+0000) |
| `--verbose` | off | Print status summary every 10 seconds |

### Timezone behaviour

By default all timestamps are UTC (`+0000`). Pass `--local-tz` to use the system timezone:

```bash
# UTC (default)
python3 launcher.py --app roamnride --traffic-mode bau
# Output: [24/Dec/2026:08:15:22 +0000]

# System local timezone
python3 launcher.py --app roamnride --traffic-mode bau --local-tz
# Output: [24/Dec/2026:13:45:22 +0530]  (example: IST)
```

---

## Elastic integration

### Filebeat configuration (example)

```yaml
filebeat.inputs:
  - type: log
    paths:
      - /var/log/httpd/apache_access.log
    fields:
      log_type: apache_access
      synthetic: true

  - type: log
    paths:
      - /var/log/httpd/app_access.log
    json.keys_under_root: true
    json.add_error_key: true
    fields:
      log_type: app_access
```

### Logstash parsing

The project is designed for Logstash to handle field parsing and enrichment. The `type` field in `app_access.log` lets you route `log`, `trace`, and `metric` records to separate pipelines or indices.

### Filtering synthetic data

All `app_access.log` records include `"synthetic": true`. Use this in index lifecycle policies, detection rule conditions, or Kibana filters to scope queries to synthetic-only data streams.

### CCS hostname correlation

The auto-detected `hostname` in app logs matches the `host.name` field in Elastic Agent OS logs exactly (both use `socket.getfqdn()`). This enables cross-cluster detection rules that join App cluster events with OS cluster events on `host.name`.

---

## systemd boot start example

```ini
[Unit]
Description=RoamNRide Synthetic Log Generator
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /opt/synthetic-log-gen/launcher.py --app roamnride --traffic-mode bau
Restart=on-failure
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

---

## Performance notes

- **Startup**: User pool of 2000 simulated users generated once at startup (~50ms)
- **Memory**: Negligible — all generation is on-the-fly with no in-memory log buffering beyond the write buffer
- **Write buffer**: Flushed every 100 lines or 1 second (`--buffer-lines` to tune)
- **Mode poll**: `/tmp/<app>_mode` checked every 5 seconds — zero overhead when file absent
- **Silent checks**: ~50ms on every run to verify Python version, stdlib, packages, and directory access
- **Host metrics**: None emitted — no interference with Elastic Agent host monitoring

---

## Tested on

- Python 3.11, RHEL 9
- Python 3.11, Ubuntu 22.04
- Python 3.8+, AlmaLinux 9 / Amazon Linux 2023

---

## Changelog

### v1.0.0
- Initial release
- Three synthetic log generators: RoamNRide, BrokenBtBooked, FixWthMe
- Apache Extended Combined access log + error log + NDJSON app_access.log
- Multi-span distributed traces (http → auth → db_query → cache → response)
- Application-layer metrics (no host-level metrics)
- Five traffic modes with runtime switching via `/tmp/<app>_mode`
- Interactive launcher with app + traffic mode menus
- `--version` flag on launcher and all three scripts
- Auto hostname detection via `socket.getfqdn()` for Elastic CCS correlation
- UTC default timestamps with `--local-tz` flag
- `--duration` in seconds (1800=30min, 3600=1hr, 86400=24hr, 604800=7days)
- First-run visible pre-checks + silent every-run checks
- Python 3.8+ · Linux only · stdlib only
