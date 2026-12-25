# synthetic-log-gen

![Version](https://img.shields.io/badge/version-1.0.1-blue) ![Python](https://img.shields.io/badge/python-3.8%2B-blue) ![Platform](https://img.shields.io/badge/platform-Linux-lightgrey)

## What is this?

`synthetic-log-gen` is a lightweight, low-dependency Python script that simulates a real-world Apache HTTP web application. It generates realistic, continuous log streams — access logs, error logs, distributed traces, and application metrics — that behave like a live production environment across six configurable traffic scenarios.

No application server required. No external dependencies beyond the Python standard library. Just run it and get a realistic log stream.

### Core software simulated

- **Apache HTTP Server 2.4.x** — access logs and error logs in native Apache format
- **Application backend** — NDJSON unified log stream covering app events, distributed traces, and application-layer metrics

### Log types generated

| Log type | File | Format | Description |
|----------|------|--------|-------------|
| **Access log** | `apache_access.log` | Apache Extended Combined | Every HTTP request with method, path, status, response size, latency (`%D`), referer, user-agent, and `X-Request-Id` |
| **Error log** | `apache_error.log` | Apache 2.4.x error format | Warnings, errors, and critical messages from Apache modules (proxy, ssl, authn, mpm, core) |
| **App log** | `app_access.log` | NDJSON (`type: log`) | Application-level request events — user, session, region, device type, event type |
| **Trace spans** | `app_access.log` | NDJSON (`type: trace`) | Multi-span distributed traces: `http → auth → db_query → cache → response`, linked by `trace_id` / `span_id` / `parent_span_id` |
| **App metrics** | `app_access.log` | NDJSON (`type: metric`) | Application-layer metrics: request queue depth, DB connection pool usage, API error rate, response time percentiles (p50/p95/p99), auth failures, and one app-specific KPI |

> App logs, traces, and metrics all share the same `app_access.log` file. The `type` field (`log` / `trace` / `metric`) differentiates them, making it easy to route them separately in any log pipeline.

### Key characteristics

- **Lightweight** — pure Python 3.8+, stdlib only, no pip install required for core functionality
- **Realistic** — 2000 simulated concurrent users, weighted status codes, latency distributions, and regional IP pools per traffic mode
- **Continuous** — streams logs in real time at a configurable EPS rate, or generates historical batch logs
- **Switchable** — change traffic mode at runtime without restarting (write to a mode file)
- **Correlated** — every access log entry, trace span, and metric for the same request shares a `trace_id` and the system hostname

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
- On every subsequent run, the cached hostname is compared to the current FQDN. If they differ, the script halts with a clear error.

---

## Quick start

### Using the launcher (recommended)

```bash
python3 launcher.py
python3 launcher.py --version
python3 launcher.py --help
```

The launcher guides you through interactive prompts covering every major option — no CLI flags required:

1. **App** — RoamNRide, BrokenBtBooked, or FixWthMe
2. **Traffic mode** — bau, burst, bottleneck, high-error, net-drop, or cruise
3. **Output directory** — path where logs are written; offers to create it if missing
4. **Run mode** — stream (real-time) or batch (historical)
5. **Duration / hours** — how long to stream, or how many hours of past data to generate
6. **Username source** — generated IDs, realistic names (faker), or a custom names file

All prompts can be bypassed by passing the equivalent flag directly.

### Launcher flags (skip any prompt)

```bash
python3 launcher.py --app roamnride --traffic-mode cruise
python3 launcher.py --app roamnride --traffic-mode bau --mode stream --duration 3600
python3 launcher.py --app roamnride --traffic-mode bau --mode batch --hours 24
python3 launcher.py --app roamnride --names-file /opt/users.txt
python3 launcher.py --app roamnride --realistic-names
python3 launcher.py --app brokenbbooked --traffic-mode burst --local-tz --verbose
```

### Direct script execution

```bash
python3 roamnride/roamnride_log_gen.py --help
python3 roamnride/roamnride_log_gen.py --traffic-mode cruise
python3 roamnride/roamnride_log_gen.py --names-file /opt/users.txt
python3 roamnride/roamnride_log_gen.py --traffic-mode bau --duration 3600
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
| `cruise` | **Auto-switches randomly between all modes** | varies | varies |

### Cruise mode

`cruise` is designed for long-running streams that need to look like a real application over time — no manual intervention required. When running in cruise mode:

- The script picks a random starting mode from the five real modes
- After a random interval (2–12 minutes), it automatically switches to a different mode
- Mode selection is weighted: `bau` (40%) appears most often, `burst` (20%), `bottleneck` (15%), `high-error` (15%), `net-drop` (10%)
- Each switch writes a `notice`-level Apache error log entry and a `mode_change` app log entry so the transition is visible in the log stream
- Manual override still works — write any mode (including `cruise`) to the mode file at any time
- Cruise is **stream only** — batch mode falls back to `bau`

```bash
# Start in cruise mode
python3 launcher.py --app roamnride --traffic-mode cruise

# Override to a specific mode while cruise is running
echo "bottleneck" > /tmp/roamnride_mode

# Resume cruise
echo "cruise" > /tmp/roamnride_mode
```

Terminal output during cruise:
```
[RoamNRide] Cruise mode: starting with 'bau' | first switch in 487s
[RoamNRide] Streaming in 'cruise (active: bau)' mode at ~50 EPS
...
[RoamNRide] Cruise: bau → burst | next switch in 312s
[RoamNRide] Cruise: burst → bottleneck | next switch in 598s
```

### Runtime mode switching (all modes)

```bash
echo "burst"       > /tmp/roamnride_mode
echo "bottleneck"  > /tmp/brokenbbooked_mode
echo "cruise"      > /tmp/fixwthme_mode
```

The script polls the mode file every 5 seconds.

---

## Username sources

All three scripts support three username modes. Pick one — they are mutually exclusive, with `--names-file` taking highest priority.

| Source | Flag | Requires | Example output |
|--------|------|----------|----------------|
| Generated IDs | *(default, no flag)* | nothing | `rider_48291`, `traveller_73920` |
| Realistic names | `--realistic-names` | `pip install faker` | `john_smith`, `sarah.jones92` |
| Custom names file | `--names-file FILE` | a text file | whatever is in your file |

### Custom names file (`--names-file`)

Create a plain text file with one username per line:

```
alice.johnson
bob_smith
carol.white
david_nguyen
```

Pass it via flag or select it in the launcher's interactive prompt:

```bash
python3 launcher.py --app roamnride --names-file /opt/users.txt
python3 roamnride/roamnride_log_gen.py --names-file /opt/users.txt
```

The script loads the file once at startup and picks randomly from it for all 2000 simulated user slots. If the file is not found or is empty, it prints a warning and falls back to generated IDs.

### Realistic names (`--realistic-names`)

Uses the `faker` library to generate human-sounding usernames. No other behaviour changes — IPs, regions, session IDs, and trace IDs are all generated the same way. If `faker` is not installed, the script falls back to generated IDs with a warning.

```bash
pip install faker
python3 launcher.py --app roamnride --realistic-names
```

### Interactive launcher prompt

When running `python3 launcher.py` without username flags, the launcher asks:

```
  Username source — how should usernames appear in logs?
    1. Generated IDs     e.g. rider_48291, traveller_73920   (default)
    2. Realistic names   e.g. john_smith, sarah.jones92      (requires: pip install faker)
    3. Custom names file Your own list of usernames from a file

  Enter number [1]:
```

Choosing **3** prompts for the file path and validates it before proceeding.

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

### app_access.log — NDJSON schema

All records include:

| Field | Type | Description |
|-------|------|-------------|
| `type` | string | `log` \| `trace` \| `metric` |
| `hostname` | string | System FQDN |
| `app` | string | `roamnride` \| `brokenbbooked` \| `fixwthme` |
| `timestamp` | string | ISO-8601 with timezone offset |
| `trace_id` | string | UUID — links log + trace spans + metric for one request |
| `traffic_mode` | string | Effective mode at time of event (in cruise: the active sub-mode, not "cruise") |
| `synthetic` | boolean | Always `true` |

---

## CLI flag reference

| Flag | Default | Description |
|------|---------|-------------|
| `--version` | — | Print version and exit |
| `--mode` | `stream` | `stream` = real-time, `batch` = historical |
| `--traffic-mode` | interactive | `bau` \| `burst` \| `bottleneck` \| `high-error` \| `net-drop` \| `cruise` |
| `--output-dir` | interactive | Log output directory; prompted if not set |
| `--hours` | `24` | Hours of historical logs (batch mode) |
| `--start` | — | ISO-8601 start timestamp (batch mode) |
| `--end` | — | ISO-8601 end timestamp (batch mode) |
| `--eps` | `50` | Target events per second |
| `--jitter` | `15` | EPS jitter percentage |
| `--duration` | `0` | Stream duration in **seconds**; `0`=indefinite. `1800`=30min, `3600`=1hr, `86400`=24hr, `604800`=7days |
| `--names-file` | — | Path to a text file with one username per line (overrides `--realistic-names`) |
| `--realistic-names` | off | Use `faker` for human-like usernames; requires `pip install faker` |
| `--seed` | — | Integer seed for reproducible output |
| `--metrics-interval` | `15` | App metrics scrape interval in seconds |
| `--buffer-lines` | `100` | Flush write buffer every N lines |
| `--local-tz` | off | Use system local timezone; default UTC |
| `--verbose` | off | Print status summary every 10 seconds |

---

## Log pipeline integration

### Filebeat configuration (example)

```yaml
filebeat.inputs:
  - type: log
    paths:
      - /var/log/httpd/apache_access.log

  - type: log
    paths:
      - /var/log/httpd/app_access.log
    json.keys_under_root: true
    json.add_error_key: true
```

### Filtering synthetic data

All `app_access.log` records include `"synthetic": true`. Use this field to scope queries to synthetic-only data streams.

---

## systemd example

```ini
[Unit]
Description=RoamNRide Synthetic Log Generator
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /opt/synthetic-log-gen/launcher.py \
  --app roamnride --traffic-mode cruise \
  --output-dir /var/log/httpd/ --mode stream --duration 0
Restart=on-failure
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

---

## Performance notes

- **Startup**: User pool of 2000 simulated users generated once (~50ms)
- **Memory**: Negligible — on-the-fly generation, no in-memory buffering beyond the write buffer
- **Write buffer**: Flushed every 100 lines or 1 second
- **Mode poll**: Checked every 5 seconds — zero overhead when file absent
- **Cruise switching**: Timer-based, checked each loop iteration — no threads, no overhead
- **Host metrics**: None emitted — no interference with host monitoring agents

---

## Tested on

- Python 3.11, RHEL 9
- Python 3.11, Ubuntu 22.04
- Python 3.8+, AlmaLinux 9 / Amazon Linux 2023

---

## Changelog

### v1.0.1

**Interactive launcher — full guided startup, no CLI knowledge required**

In v1.0.0 all configuration options required CLI flags. v1.0.1 moves every major option into the launcher's interactive prompt flow so the script can be started by simply running `python3 launcher.py` and answering questions:

- **Username source prompt** (new): choose between generated IDs, realistic faker names, or a custom names file — all selectable interactively without knowing any flag names
- **Custom names file prompt** (new): when option 3 is selected, the launcher asks for the file path, validates it exists and contains at least one entry, and retries on failure before proceeding
- **Output directory prompt**: asks where to write logs; if the directory does not exist, offers to create it on the spot
- **Run mode prompt**: stream vs batch, with descriptions
- **Duration / hours prompt**: seconds for stream mode with common reference values; hours for batch mode
- Any prompt is bypassed when the equivalent flag is passed on the CLI, so both workflows are supported

**New flag: `--names-file FILE`**

- Load usernames from a plain text file (one username per line)
- Highest priority: overrides `--realistic-names` and generated IDs
- Available in both launcher and direct script execution
- Graceful fallback to generated IDs if file is missing, unreadable, or empty

**`--realistic-names` promoted to interactive choice**

- Previously a silent CLI-only flag
- Now surfaced as option 2 in the username source prompt so users are aware of it without reading the docs

**README**
- New **Username sources** section with comparison table and examples
- Launcher quick-start updated to list all six interactive prompts
- CLI flag reference updated: `--names-file` added, `--output-dir` noted as interactive

---

### v1.0.0
- Initial release
- Three synthetic log generators: RoamNRide, BrokenBtBooked, FixWthMe
- Apache Extended Combined access log + error log + NDJSON app_access.log
- Multi-span distributed traces (http → auth → db_query → cache → response)
- Application-layer metrics
- Six traffic modes: bau, burst, bottleneck, high-error, net-drop, **cruise**
- Cruise mode: autonomous weighted random switching every 2–12 minutes
- Interactive launcher with guided prompts for app, traffic mode, output directory, run mode, and duration
- `--version` flag, `--local-tz` flag, `--duration` in seconds
- Auto hostname detection via `socket.getfqdn()`
- Python 3.8+ · Linux only · stdlib only
