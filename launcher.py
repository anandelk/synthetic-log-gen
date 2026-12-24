#!/usr/bin/env python3
"""
launcher.py — synthetic-log-gen Application Launcher

Interactive script initiator for all three synthetic log generators.
Provides three interactive prompts: application, traffic mode, output directory.
All three can be skipped with explicit flags.

Usage:
  python3 launcher.py                                    # full interactive
  python3 launcher.py --app roamnride                   # skip app menu
  python3 launcher.py --app roamnride --traffic-mode bau # skip app + mode menus
  python3 launcher.py --app roamnride --traffic-mode bau --output-dir /tmp/logs/
  python3 launcher.py --app brokenbbooked --traffic-mode burst --local-tz
  python3 launcher.py --app fixwthme --mode batch --hours 12
  python3 launcher.py --version

All flags after --app, --traffic-mode, and --output-dir are passed through
to the selected script unchanged.

systemd example:
  ExecStart=/usr/bin/python3 /opt/synthetic-log-gen/launcher.py \\
    --app roamnride --traffic-mode bau --output-dir /var/log/httpd/
"""

import argparse
import importlib.util
import os
import sys
from pathlib import Path

VERSION = "1.0.0"

APPS = {
    "roamnride":     ("roamnride/roamnride_log_gen.py",         "Solo Ride & Safety Companion"),
    "brokenbbooked": ("brokenbbooked/brokenbbooked_log_gen.py", "Budget Travel & Hostel Booking"),
    "fixwthme":      ("fixwthme/fixwthme_log_gen.py",           "On-demand Home Repair & Handyman Booking"),
}

TRAFFIC_MODES = ["bau", "burst", "bottleneck", "high-error", "net-drop"]
DEFAULT_OUTPUT_DIR = "/var/log/httpd/"


def build_parser():
    p = argparse.ArgumentParser(
        prog="launcher.py",
        description="synthetic-log-gen — Application Launcher",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python3 launcher.py
  python3 launcher.py --app roamnride
  python3 launcher.py --app roamnride --traffic-mode bau
  python3 launcher.py --app roamnride --traffic-mode bau --output-dir /tmp/logs/
  python3 launcher.py --app brokenbbooked --traffic-mode burst --local-tz --verbose
  python3 launcher.py --app roamnride --traffic-mode bau --duration 1800   # 30 min
  python3 launcher.py --app roamnride --traffic-mode bau --duration 3600   # 1 hour
  python3 launcher.py --app roamnride --traffic-mode bau --duration 86400  # 24 hours
"""
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    p.add_argument("--app", choices=list(APPS.keys()), default=None,
                   help="Application to run (skips interactive app menu)")
    p.add_argument("--traffic-mode", choices=TRAFFIC_MODES, default=None,
                   help="Traffic mode (skips interactive mode menu)")
    p.add_argument("--output-dir", default=None,
                   help=f"Log output directory (skips interactive path prompt; default: {DEFAULT_OUTPUT_DIR})")
    return p


def prompt_app():
    app_list = list(APPS.items())
    print()
    print("  Select an application to run:")
    print()
    for i, (key, (_, desc)) in enumerate(app_list, 1):
        print(f"    {i}. {key:<18} \u2014 {desc}")
    print()
    try:
        choice = input("  Enter number [1]: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)
    if not choice:
        return app_list[0][0]
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(app_list):
            return app_list[idx][0]
    except ValueError:
        pass
    return app_list[0][0]


def prompt_mode():
    print()
    print("  Select traffic mode:")
    print()
    for i, m in enumerate(TRAFFIC_MODES, 1):
        default = "  (default)" if m == "bau" else ""
        print(f"    {i}. {m}{default}")
    print()
    try:
        choice = input("  Enter number [1]: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)
    if not choice:
        return "bau"
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(TRAFFIC_MODES):
            return TRAFFIC_MODES[idx]
    except ValueError:
        pass
    return "bau"


def prompt_output_dir():
    print()
    print(f"  Output directory for log files:")
    print(f"  (press Enter to use default: {DEFAULT_OUTPUT_DIR})")
    print()
    try:
        choice = input(f"  Path [{DEFAULT_OUTPUT_DIR}]: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)
    path = choice if choice else DEFAULT_OUTPUT_DIR
    # Validate / create directory
    p = Path(path)
    if not p.exists():
        print()
        print(f"  Directory does not exist: {path}")
        try:
            create = input("  Create it now? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            sys.exit(0)
        if create == "y":
            try:
                p.mkdir(parents=True, exist_ok=True)
                print(f"  Created: {path}")
            except OSError as e:
                print(f"\n  [ERROR] Could not create directory: {e}")
                print(f"  Try: sudo mkdir -p {path} && sudo chown $(whoami) {path}")
                sys.exit(1)
        else:
            print("  Exiting. Please create the directory and try again.")
            sys.exit(0)
    return str(p)


def main():
    parser = build_parser()

    # Split known launcher args from passthrough args
    known, passthrough = parser.parse_known_args()

    print()
    print("=" * 44)
    print("  synthetic-log-gen \u2014 Application Launcher")
    print(f"  v{VERSION}")
    print("=" * 44)

    app_key      = known.app          if known.app          else prompt_app()
    traffic_mode = known.traffic_mode if known.traffic_mode else prompt_mode()
    output_dir   = known.output_dir   if known.output_dir   else prompt_output_dir()

    script_rel, description = APPS[app_key]
    script_path = Path(__file__).resolve().parent / script_rel

    if not script_path.exists():
        print(f"\n[Launcher] ERROR: Script not found: {script_path}")
        sys.exit(1)

    # Build summary banner
    extra = " ".join(passthrough)
    print()
    print(f"  App:        {app_key} \u2014 {description}")
    print(f"  Mode:       {traffic_mode}")
    print(f"  Output dir: {output_dir}")
    if extra:
        print(f"  Flags:      {extra}")
    print()
    print(f"[Launcher] Starting {app_key} in {traffic_mode} mode...")
    print()

    # Rewrite sys.argv so the target script's argparse sees the right args
    new_argv = [
        str(script_path),
        "--traffic-mode", traffic_mode,
        "--output-dir", output_dir,
    ] + passthrough
    sys.argv = new_argv

    # Dynamically load and run the target script
    spec = importlib.util.spec_from_file_location(app_key, script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main()


if __name__ == "__main__":
    main()
