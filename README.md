# Synthetic Log Generators

Realistic synthetic Apache log generators for three fictional applications — built for Elastic SIEM testing, detection rule development, and observability dashboarding.

> **Platform:** Linux only (RHEL, Debian, Ubuntu, AlmaLinux, Amazon Linux, any flavor)  
> **Windows:** Not supported.

---

## Applications

| Script | App | Business Nature |
|---|---|---|
| `roamnride/roamnride_log_gen.py` | **RoamNRide** | Solo Ride & Safety Companion |
| `brokenbbooked/brokenbbooked_log_gen.py` | **BrokenBtBooked** | Budget Travel & Hostel Booking |
| `fixwthme/fixwthme_log_gen.py` | **FixWthMe** | On-demand Home Repair & Handyman Booking |

Each script generates three correlated log files:
- `apache_access.log` — Apache 2.4.x Extended Combined Log Format
- `apache_error.log` — Apache 2.4.x error log format
- `app_access.log` — NDJSON (app logs + multi-span traces + app metrics in one file, differentiated by `type` field)

---

## Repository Structure

```
synthetic-log-gen/
├── shared/
│   ├── precheck.py          # Visible first-run pre-check
│   ├── silent_check.py      # Hidden background checks (every run)
│   ├── hostname_check.py    # Hostname detection, confirmation, change detection
│   └── app_writer.py        # Unified NDJSON writer (logs + traces + metrics)
├── roamnride/
│   └── roamnride_log_gen.py
├── brokenbbooked/
│   └── brokenbbooked_log_gen.py
├── fixwthme/
│   └── fixwthme_log_gen.py
└── README.md
```

---

## Pre-requisites (Linux)

### 1. Verify Python version
```bash
python3 --version
# Required: Python 3.8 or higher
```

### 2. Verify or create output directory
```bash
# Default output directory
sudo mkdir -p /var/log/httpd/
sudo chown $(whoami) /var/log/httpd/

# Or use a custom directory via --output-dir
mkdir -p /home/youruser/synth-logs/
```

### 3. Verify hostname (IMPORTANT for Elastic correlation)

All synthetic logs use the **system hostname** automatically via `socket.getfqdn()`.  
This ensures synthetic app logs correlate correctly with OS logs in Elastic via CCS.

```bash
# Check current hostname
hostnamectl

# Change hostname if needed (before running the script)
sudo hostnamectl set-hostname your-desired-hostname

# Verify
hostnamectl
```

> The script will prompt you to confirm the detected hostname on first run.  
> If the hostname changes after a confirmed run, the script halts with a clear error.

### 4. Optional package (not required for core functionality)
```bash
# Only needed if using --realistic-names flag
# Install at your own risk from PyPI only
pip install faker
# Minimum version: faker>=18.0.0
```

---

## Quick Start

```bash
# Clone the repo
git clone https://github.com/anandelk/synthetic-log-gen.git
cd synthetic-log-gen

# Run RoamNRide (interactive mode menu)
python3 roamnride/roamnride_log_gen.py

# Run BrokenBtBooked
python3 brokenbbooked/brokenbbooked_log_gen.py

# Run FixWthMe
python3 fixwthme/fixwthme_log_gen.py
```

---

## Command Reference (Linux)

### Start — interactive mode selection
```bash
python3 roamnride/roamnride_log_gen.py
```
Displays:
```
  Select traffic mode:
    1. bau        (default)
    2. burst
    3. bottleneck
    4. high-error
    5. net-drop

  Enter number [1]:
```

### Start — set mode directly
```bash
python3 roamnride/roamnride_log_gen.py --traffic-mode bau
python3 roamnride/roamnride_log_gen.py --traffic-mode burst
python3 roamnride/roamnride_log_gen.py --traffic-mode bottleneck
python3 roamnride/roamnride_log_gen.py --traffic-mode high-error
python3 roamnride/roamnride_log_gen.py --traffic-mode net-drop
```

### Stop
```
Ctrl+C
```
The script shuts down gracefully and closes all log files.

### Run continuously (no timeout)
```bash
python3 roamnride/roamnride_log_gen.py --mode stream --duration 0
```

### Run in background (non-terminating)
```bash
nohup python3 roamnride/roamnride_log_gen.py --mode stream --traffic-mode bau > /dev/null 2>&1 &
echo $! > /tmp/roamnride.pid
```

### Stop background process
```bash
kill $(cat /tmp/roamnride.pid)
```

### Change mode while script is running
```bash
# RoamNRide
echo "burst" > /tmp/roamnride_mode

# BrokenBtBooked
echo "bottleneck" > /tmp/brokenbbooked_mode

# FixWthMe
echo "high-error" > /tmp/fixwthme_mode

# Valid modes: bau | burst | bottleneck | high-error | net-drop
```
The script polls the mode file every 5 seconds and switches automatically.  
A mode change notice is written to `apache_error.log` and `app_access.log`.

### Batch mode — generate historical logs
```bash
# Last 24 hours
python3 roamnride/roamnride_log_gen.py --mode batch --hours 24

# Custom time range (ISO-8601)
python3 roamnride/roamnride_log_gen.py --mode batch --start 2026-12-01T00:00:00 --end 2026-12-07T23:59:59
```

### Custom output directory
```bash
python3 roamnride/roamnride_log_gen.py --output-dir /home/youruser/synth-logs/
```

### Reproducible output (fixed seed)
```bash
python3 roamnride/roamnride_log_gen.py --seed 42
```

### Verbose status
```bash
python3 roamnride/roamnride_log_gen.py --verbose
# Prints: mode, event count, elapsed time every 10 seconds
```

### Boot start — systemd (Linux)
```bash
sudo nano /etc/systemd/system/roamnride-loggen.service
```

Paste:
```ini
[Unit]
Description=RoamNRide Synthetic Log Generator
After=network.target

[Service]
ExecStart=/usr/bin/python3 /opt/synthetic-log-gen/roamnride/roamnride_log_gen.py --mode stream --traffic-mode bau
Restart=on-failure
User=apache
StandardOutput=null
StandardError=journal

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable roamnride-loggen
sudo systemctl start roamnride-loggen

# Check status
sudo systemctl status roamnride-loggen

# View logs
sudo journalctl -u roamnride-loggen -f
```

---

## Traffic Modes

| Mode | Description | EPS | Error Rate | Response p95 |
|---|---|---|---|---|
| `bau` | Normal business-as-usual | 1x | <2% 5xx | ~300ms |
| `burst` | Sudden traffic spike (10x, 2–5 min) | 10x | <3% 5xx | ~500ms |
| `bottleneck` | DB/backend saturation | 0.8x | 5–10% 5xx (502/504) | 2,000–8,000ms |
| `high-error` | Elevated error state | 1x | >30% 4xx+5xx | ~600ms |
| `net-drop` | Network instability, connection resets | 0.5x | Mixed 499s | Mixed |

---

## Output Files

### apache_access.log
Apache 2.4.x Extended Combined Log Format:
```
%h %l %u %t "%r" %>s %b "%{Referer}i" "%{User-Agent}i" %D "%{X-Request-Id}o"
```

### apache_error.log
Apache 2.4.x error log format:
```
[Day Mon DD HH:MM:SS.usec YYYY] [module:level] [pid PID] [client IP:port] message
```

### app_access.log (NDJSON)
Single file containing three record types, differentiated by the `type` field.
Logstash should split and route by `type` to the appropriate Elastic indices.

**Shared fields (all types):**
```json
{
  "type": "log | trace | metric",
  "hostname": "<system-hostname>",
  "app": "roamnride | brokenbbooked | fixwthme",
  "timestamp": "2026-12-24T10:30:00.123Z",
  "trace_id": "<uuid4>",
  "traffic_mode": "bau",
  "synthetic": true
}
```

**type: log** — App access entry  
**type: trace** — Multi-span trace (http → auth → db_query → cache → response)  
**type: metric** — Application-layer metrics only (no host-level CPU/memory)

---

## All CLI Flags

| Flag | Default | Description |
|---|---|---|
| `--mode` | `stream` | `batch` or `stream` |
| `--traffic-mode` | interactive | `bau` \| `burst` \| `bottleneck` \| `high-error` \| `net-drop` |
| `--output-dir` | `/var/log/httpd/` | Log output directory |
| `--hours` | `24` | Hours of historical logs (batch mode) |
| `--start` | — | ISO-8601 start timestamp (batch mode) |
| `--end` | — | ISO-8601 end timestamp (batch mode) |
| `--eps` | `50` | Target events per second |
| `--jitter` | `15` | EPS jitter percentage |
| `--duration` | `0` | Stream duration in seconds; `0` = indefinite |
| `--seed` | — | Integer seed for reproducible output |
| `--metrics-interval` | `15` | App metrics scrape interval (seconds) |
| `--realistic-names` | off | Use faker for usernames (requires faker>=18.0.0) |
| `--buffer-lines` | `100` | Flush buffer every N lines |
| `--verbose` | off | Print status every 10 seconds |

---

## Notes for Elastic Integration

- **Hostname correlation:** All logs use `socket.getfqdn()` — the same hostname Elastic Agent reports in OS logs. This ensures CCS-based detection rules join correctly across App and OS clusters.
- **Synthetic flag:** Every `app_access.log` record contains `"synthetic": true` for data stream identification in your App cluster.
- **No host-level metrics:** `app_access.log` emits application-layer metrics only (request queue, DB pool, error rate, response times). Host-level metrics (CPU, memory, disk) are owned exclusively by Elastic Agent — no interference.
- **Logstash routing:** Route `app_access.log` records by `type` field: `log` → app log index, `trace` → trace index, `metric` → metrics index.

---

## Performance

- Memory: ≤150 MB RSS at any point
- CPU: ≤5% single core at 100 EPS on 1 vCPU / 512 MB RAM
- Buffered I/O: flushed every 100 lines or 1 second, whichever comes first
- No external HTTP calls, no DB connections, no subprocess spawning
- Standard library only (no mandatory third-party packages)
