#!/usr/bin/env python3
"""
launcher.py — synthetic-log-gen Application Launcher

Full interactive launcher for all three synthetic log generators.
Guides the user through all key options based on the run mode chosen.

Interactive prompts (each skippable with the corresponding flag):
  1. Application selection       --app
  2. Traffic mode                --traffic-mode
  3. Output directory            --output-dir
  4. Run mode (stream / batch)   --mode
  5a. Stream: duration           --duration
  5b. Batch:  hours of history   --hours

All remaining flags are passed through to the selected script unchanged.

Usage:
  python3 launcher.py                                              # full interactive
  python3 launcher.py --app roamnride --traffic-mode bau           # skip app + mode
  python3 launcher.py --app roamnride --traffic-mode bau \\
      --output-dir /tmp/logs/ --mode stream --duration 3600
  python3 launcher.py --app fixwthme --mode batch --hours 12
  python3 launcher.py --version

systemd example:
  ExecStart=/usr/bin/python3 /opt/synthetic-log-gen/launcher.py \\
    --app roamnride --traffic-mode bau --output-dir /var/log/httpd/ \\
    --mode stream --duration 0
"""

import argparse
import importlib.util
import sys
from pathlib import Path

VERSION = "1.0.0"

APPS = {
    "roamnride":     ("roamnride/roamnride_log_gen.py",         "Solo Ride & Safety Companion"),
    "brokenbbooked": ("brokenbbooked/brokenbbooked_log_gen.py", "Budget Travel & Hostel Booking"),
    "fixwthme":      ("fixwthme/fixwthme_log_gen.py",           "On-demand Home Repair & Handyman Booking"),
}

TRAFFIC_MODES    = ["bau", "burst", "bottleneck", "high-error", "net-drop"]
DEFAULT_OUT_DIR = "/var/log/httpd/"
MODE_FILES       = {
    "roamnride":     "/tmp/roamnride_mode",
    "brokenbbooked": "/tmp/brokenbbooked_mode",
    "fixwthme":      "/tmp/fixwthme_mode",
}


def build_parser():
    p = argparse.ArgumentParser(
        prog="launcher.py",
        description="synthetic-log-gen — Application Launcher",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python3 launcher.py
  python3 launcher.py --app roamnride --traffic-mode bau
  python3 launcher.py --app roamnride --traffic-mode bau --output-dir /tmp/logs/
  python3 launcher.py --app roamnride --traffic-mode bau --mode stream --duration 3600
  python3 launcher.py --app roamnride --traffic-mode bau --mode batch --hours 24
  python3 launcher.py --app brokenbbooked --traffic-mode burst --local-tz --verbose

--duration accepts seconds only (stream mode):
  --duration 0       run indefinitely (default)
  --duration 1800    30 minutes
  --duration 3600    1 hour
  --duration 86400   24 hours
  --duration 604800  7 days
"""
    )
    p.add_argument("--version",      action="version", version=f"%(prog)s {VERSION}")
    p.add_argument("--app",          choices=list(APPS.keys()), default=None,
                   help="Application to run (skips app menu)")
    p.add_argument("--traffic-mode", choices=TRAFFIC_MODES, default=None,
                   help="Traffic mode (skips mode menu)")
    p.add_argument("--output-dir",   default=None,
                   help=f"Log output directory (skips path prompt; default: {DEFAULT_OUT_DIR})")
    p.add_argument("--mode",         choices=["stream", "batch"], default=None,
                   help="Run mode: stream=real-time, batch=historical (skips run mode prompt)")
    p.add_argument("--duration",     type=int, default=None,
                   help="Stream duration in seconds; 0=indefinite (skips duration prompt)")
    p.add_argument("--hours",        type=int, default=None,
                   help="Hours of historical data for batch mode (skips hours prompt)")
    return p


# ── interactive prompts ────────────────────────────────────────────────────────

def _input(prompt, default=None):
    """Prompt helper. Returns stripped input or default on empty/EOF."""
    try:
        val = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)
    return val if val else default


def prompt_app():
    app_list = list(APPS.items())
    print()
    print("  Select an application to run:")
    print()
    for i, (key, (_, desc)) in enumerate(app_list, 1):
        print(f"    {i}. {key:<18} \u2014 {desc}")
    print()
    choice = _input("  Enter number [1]: ", "1")
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(app_list):
            return app_list[idx][0]
    except ValueError:
        pass
    return app_list[0][0]


def prompt_traffic_mode():
    print()
    print("  Select traffic mode:")
    print()
    for i, m in enumerate(TRAFFIC_MODES, 1):
        tag = "  (default)" if m == "bau" else ""
        print(f"    {i}. {m}{tag}")
    print()
    choice = _input("  Enter number [1]: ", "1")
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(TRAFFIC_MODES):
            return TRAFFIC_MODES[idx]
    except ValueError:
        pass
    return "bau"


def prompt_output_dir():
    print()
    print("  Output directory for log files:")
    print(f"  (press Enter to use default: {DEFAULT_OUT_DIR})")
    print()
    path_str = _input(f"  Path [{DEFAULT_OUT_DIR}]: ", DEFAULT_OUT_DIR)
    p = Path(path_str)
    if not p.exists():
        print()
        print(f"  Directory does not exist: {path_str}")
        create = _input("  Create it now? [y/N]: ", "n")
        if create.lower() == "y":
            try:
                p.mkdir(parents=True, exist_ok=True)
                print(f"  Created: {path_str}")
            except OSError as e:
                print(f"\n  [ERROR] Could not create directory: {e}")
                print(f"  Try: sudo mkdir -p {path_str} && sudo chown $(whoami) {path_str}")
                sys.exit(1)
        else:
            print("  Exiting. Please create the directory and try again.")
            sys.exit(0)
    return str(p)


def prompt_run_mode():
    print()
    print("  Select run mode:")
    print()
    print("    1. stream   — generate logs in real time  (default)")
    print("    2. batch    — generate historical logs and exit")
    print()
    choice = _input("  Enter number [1]: ", "1")
    return "batch" if choice.strip() == "2" else "stream"


def prompt_duration():
    print()
    print("  How long should the stream run?")
    print("  (duration in seconds; press Enter for indefinite)")
    print()
    print("    Common values:  1800 = 30 min  |  3600 = 1 hr  |  86400 = 24 hr  |  604800 = 7 days")
    print()
    choice = _input("  Duration in seconds [0 = indefinite]: ", "0")
    try:
        return max(0, int(choice))
    except ValueError:
        return 0


def prompt_hours():
    print()
    print("  How many hours of past data should be generated?")
    print("  (press Enter for default: 24 hours)")
    print()
    choice = _input("  Hours [24]: ", "24")
    try:
        return max(1, int(choice))
    except ValueError:
        return 24


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = build_parser()
    known, passthrough = parser.parse_known_args()

    print()
    print("=" * 44)
    print("  synthetic-log-gen \u2014 Application Launcher")
    print(f"  v{VERSION}")
    print("=" * 44)

    # Step 1: app
    app_key      = known.app          if known.app          else prompt_app()
    # Step 2: traffic mode
    traffic_mode = known.traffic_mode if known.traffic_mode else prompt_traffic_mode()
    # Step 3: output directory
    output_dir   = known.output_dir   if known.output_dir   else prompt_output_dir()
    # Step 4: run mode
    run_mode     = known.mode         if known.mode         else prompt_run_mode()

    # Step 5: mode-specific option
    if run_mode == "stream":
        duration = known.duration if known.duration is not None else prompt_duration()
    else:
        hours    = known.hours    if known.hours    is not None else prompt_hours()

    # ── summary banner ────────────────────────────────────────────────────────
    _, description = APPS[app_key]
    extra = " ".join(passthrough)
    print()
    print("  " + "-" * 40)
    print(f"  App:        {app_key} \u2014 {description}")
    print(f"  Mode:       {traffic_mode}")
    print(f"  Run:        {run_mode}", end="")
    if run_mode == "stream":
        dur_label = f"{duration}s" if duration > 0 else "indefinite"
        print(f"  |  duration: {dur_label}")
    else:
        print(f"  |  history:  {hours}h")
    print(f"  Output:     {output_dir}")
    if extra:
        print(f"  Flags:      {extra}")
    print("  " + "-" * 40)

    if run_mode == "stream":
        mode_file = MODE_FILES.get(app_key, f"/tmp/{app_key}_mode")
        print()
        print("  To change traffic mode while running:")
        for m in TRAFFIC_MODES:
            print(f"    echo \"{m}\" > {mode_file}")

    print()
    print(f"[Launcher] Starting {app_key} in {traffic_mode} mode...")
    print()

    # ── build argv for target script ──────────────────────────────────────────
    script_path = Path(__file__).resolve().parent / APPS[app_key][0]
    if not script_path.exists():
        print(f"[Launcher] ERROR: Script not found: {script_path}")
        sys.exit(1)

    new_argv = [
        str(script_path),
        "--traffic-mode", traffic_mode,
        "--output-dir",   output_dir,
        "--mode",         run_mode,
    ]
    if run_mode == "stream":
        new_argv += ["--duration", str(duration)]
    else:
        new_argv += ["--hours", str(hours)]
    new_argv += passthrough

    sys.argv = new_argv

    # ── dynamically load and run the target script ────────────────────────────
    spec = importlib.util.spec_from_file_location(app_key, script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main()


if __name__ == "__main__":
    main()
