#!/usr/bin/env python3
"""
launcher.py — Synthetic Log Generator Initiator

Select which application to run on this server and which traffic mode to simulate.
All additional flags pass through to the selected script unchanged.

Usage (Linux):
  python3 launcher.py                                      # full interactive menus
  python3 launcher.py --app roamnride                      # skip app menu only
  python3 launcher.py --app brokenbbooked --traffic-mode burst
  python3 launcher.py --app fixwthme --traffic-mode bau --eps 100 --verbose
  python3 launcher.py --help

Change mode while running:
  echo "burst" > /tmp/roamnride_mode       # RoamNRide
  echo "burst" > /tmp/brokenbbooked_mode   # BrokenBtBooked
  echo "burst" > /tmp/fixwthme_mode        # FixWthMe

Boot start (systemd):
  ExecStart=/usr/bin/python3 /opt/synthetic-log-gen/launcher.py --app roamnride --traffic-mode bau

Apps:
  roamnride      RoamNRide         — Solo Ride & Safety Companion
  brokenbbooked  BrokenBtBooked    — Budget Travel & Hostel Booking
  fixwthme       FixWthMe          — On-demand Home Repair & Handyman Booking

Traffic modes:
  bau | burst | bottleneck | high-error | net-drop
"""

import argparse
import importlib.util
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# App registry
# ---------------------------------------------------------------------------
APPS = {
    "roamnride": (
        "roamnride/roamnride_log_gen.py",
        "RoamNRide",
        "Solo Ride & Safety Companion"
    ),
    "brokenbbooked": (
        "brokenbbooked/brokenbbooked_log_gen.py",
        "BrokenBtBooked",
        "Budget Travel & Hostel Booking"
    ),
    "fixwthme": (
        "fixwthme/fixwthme_log_gen.py",
        "FixWthMe",
        "On-demand Home Repair & Handyman Booking"
    ),
}

TRAFFIC_MODES = ["bau", "burst", "bottleneck", "high-error", "net-drop"]

_ROOT = Path(__file__).resolve().parent


# ---------------------------------------------------------------------------
# Interactive menus
# ---------------------------------------------------------------------------
def prompt_app():
    app_keys = list(APPS.keys())
    print()
    print("  Select application to run on this server:")
    for i, key in enumerate(app_keys, 1):
        _, name, nature = APPS[key]
        print(f"    {i}. {name:<18} — {nature}")
    print()
    try:
        choice = input("  Enter number [1]: ").strip()
    except (EOFError, KeyboardInterrupt):
        return app_keys[0]
    if not choice:
        return app_keys[0]
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(app_keys):
            return app_keys[idx]
    except ValueError:
        pass
    print("  Invalid choice — defaulting to roamnride")
    return app_keys[0]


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
# Argument parsing
# ---------------------------------------------------------------------------
def parse_launcher_args():
    """
    Parse only --app and --traffic-mode from argv.
    Everything else is collected as passthrough args for the target script.
    """
    p = argparse.ArgumentParser(
        prog="launcher.py",
        description="Synthetic Log Generator Initiator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python3 launcher.py\n"
            "  python3 launcher.py --app roamnride\n"
            "  python3 launcher.py --app brokenbbooked --traffic-mode burst\n"
            "  python3 launcher.py --app fixwthme --traffic-mode bau --eps 100 --local-tz --verbose\n"
        )
    )
    p.add_argument(
        "--app",
        choices=list(APPS.keys()),
        default=None,
        help="Application to run on this server (default: interactive menu)"
    )
    p.add_argument(
        "--traffic-mode",
        choices=TRAFFIC_MODES,
        default=None,
        help="Traffic simulation mode (default: interactive menu)"
    )
    # parse_known_args: everything unrecognised passes through to the target script
    known, remaining = p.parse_known_args()
    return known, remaining


# ---------------------------------------------------------------------------
# Script loader
# ---------------------------------------------------------------------------
def load_and_run(app_key, traffic_mode, passthrough_args):
    script_rel, name, _ = APPS[app_key]
    script_path = _ROOT / script_rel

    if not script_path.exists():
        print(f"\n[Launcher] ERROR: Script not found: {script_path}")
        print(f"  Ensure the repo is fully cloned and the path is correct.")
        sys.exit(1)

    print(f"\n[Launcher] ——————————————————————————————")
    print(f"[Launcher] App          : {name}")
    print(f"[Launcher] Traffic mode : {traffic_mode}")
    if passthrough_args:
        print(f"[Launcher] Extra flags  : {' '.join(passthrough_args)}")
    print(f"[Launcher] ——————————————————————————————\n")

    # Rewrite sys.argv so the target script's argparse sees the right args
    sys.argv = [str(script_path), "--traffic-mode", traffic_mode] + passthrough_args

    # Dynamically load and execute the selected script
    spec = importlib.util.spec_from_file_location(app_key, str(script_path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    known, remaining = parse_launcher_args()

    # Step 1: App selection
    app_key = known.app if known.app else prompt_app()

    # Step 2: Traffic mode selection
    # Only prompt if not passed AND not already in passthrough args
    traffic_mode = known.traffic_mode
    if not traffic_mode:
        # Check if --traffic-mode is hiding in passthrough args
        if "--traffic-mode" in remaining:
            idx = remaining.index("--traffic-mode")
            if idx + 1 < len(remaining):
                traffic_mode = remaining[idx + 1]
                remaining = [a for i, a in enumerate(remaining)
                             if i != idx and i != idx + 1]
        else:
            traffic_mode = prompt_mode()

    load_and_run(app_key, traffic_mode, remaining)


if __name__ == "__main__":
    main()
