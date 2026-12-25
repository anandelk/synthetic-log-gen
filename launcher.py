#!/usr/bin/env python3
"""
launcher.py — Interactive launcher for synthetic-log-gen

Usage:
  python3 launcher.py                              # fully interactive
  python3 launcher.py --app roamnride
  python3 launcher.py --app roamnride --traffic-mode cruise
  python3 launcher.py --app roamnride --traffic-mode bau --mode stream --duration 3600
  python3 launcher.py --app roamnride --traffic-mode bau --mode batch --hours 24
  python3 launcher.py --version
  python3 launcher.py --help
"""

import argparse
import importlib.util
import sys
from pathlib import Path

_LAUNCHER_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_LAUNCHER_DIR / "shared"))
from version import VERSION

APPS = {
    "roamnride":     _LAUNCHER_DIR / "roamnride"     / "roamnride_log_gen.py",
    "brokenbbooked": _LAUNCHER_DIR / "brokenbbooked" / "brokenbbooked_log_gen.py",
    "fixwthme":      _LAUNCHER_DIR / "fixwthme"      / "fixwthme_log_gen.py",
}
TRAFFIC_MODES = ["bau", "burst", "bottleneck", "high-error", "net-drop", "cruise"]
RUN_MODES     = ["stream", "batch"]


def _input(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return ""


def build_parser():
    p = argparse.ArgumentParser(
        prog="launcher.py",
        description="synthetic-log-gen launcher — interactive guided startup",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
apps:
  roamnride       Solo Ride & Safety Companion
  brokenbbooked   Budget Travel & Hostel Booking
  fixwthme        On-demand Home Repair & Handyman

traffic modes:
  bau, burst, bottleneck, high-error, net-drop, cruise

username modes (pick one):
  --names-file <path>   Text file, one username per line  [highest priority]
  --realistic-names     Faker-generated human-like names  [requires: pip install faker]
  (neither)             Generated IDs like rider_48291    [default]

examples:
  python3 launcher.py
  python3 launcher.py --app roamnride --traffic-mode cruise
  python3 launcher.py --app roamnride --names-file /opt/users.txt
  python3 launcher.py --app roamnride --realistic-names
"""
    )
    p.add_argument("--version",          action="version", version=f"%(prog)s {VERSION}")
    p.add_argument("--app",              choices=list(APPS.keys()), default=None)
    p.add_argument("--traffic-mode",     choices=TRAFFIC_MODES,     default=None)
    p.add_argument("--output-dir",       default=None)
    p.add_argument("--mode",             choices=RUN_MODES,          default=None)
    p.add_argument("--duration",         type=int,                   default=None)
    p.add_argument("--hours",            type=int,                   default=None)
    p.add_argument("--realistic-names",  action="store_true",
                   help="Use faker for realistic usernames (requires: pip install faker)")
    p.add_argument("--names-file",       default=None, metavar="FILE",
                   help="Path to a text file with one username per line (overrides --realistic-names)")
    p.add_argument("--local-tz",         action="store_true")
    p.add_argument("--verbose",          action="store_true")
    p.add_argument("--eps",              type=float, default=None)
    p.add_argument("--seed",             type=int,   default=None)
    return p


# ---------------------------------------------------------------------------
# Interactive prompts
# ---------------------------------------------------------------------------

def prompt_app():
    print()
    print("  Select application:")
    app_list = list(APPS.keys())
    descs = {
        "roamnride":     "Solo Ride & Safety Companion",
        "brokenbbooked": "Budget Travel & Hostel Booking",
        "fixwthme":      "On-demand Home Repair & Handyman",
    }
    for i, a in enumerate(app_list, 1):
        print(f"    {i}. {a:<18} {descs[a]}")
    print()
    choice = _input("  Enter number [1]: ")
    if not choice:
        return app_list[0]
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(app_list):
            return app_list[idx]
    except ValueError:
        pass
    return app_list[0]


def prompt_traffic_mode():
    print()
    print("  Select traffic mode:")
    descs = {
        "bau":        "Normal traffic (default)",
        "burst":      "10x traffic spike",
        "bottleneck": "Backend overload — 502/503/504 surge",
        "high-error": "Auth and input errors dominate",
        "net-drop":   "Network drops and client disconnects",
        "cruise":     "Auto-switches randomly between all modes ← real-world simulation",
    }
    for i, m in enumerate(TRAFFIC_MODES, 1):
        print(f"    {i}. {m:<14} {descs[m]}")
    print()
    choice = _input("  Enter number [1]: ")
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
    default = "/var/log/httpd/"
    choice = _input(f"  Output directory [{default}]: ")
    out = choice if choice else default
    path = Path(out)
    if not path.exists():
        print(f"  Directory '{out}' does not exist.")
        create = _input("  Create it now? [y/N]: ").lower()
        if create in ("y", "yes"):
            try:
                path.mkdir(parents=True, exist_ok=True)
                print(f"  Created: {out}")
            except OSError as e:
                print(f"  Could not create directory: {e}")
                sys.exit(1)
        else:
            print("  Exiting. Please create the directory and retry.")
            sys.exit(0)
    return out


def prompt_run_mode():
    print()
    print("  Select run mode:")
    print("    1. stream   Real-time continuous log generation (default)")
    print("    2. batch    Generate historical logs for a past time window")
    print()
    choice = _input("  Enter number [1]: ")
    if not choice or choice == "1":
        return "stream"
    if choice == "2":
        return "batch"
    return "stream"


def prompt_duration():
    print()
    print("  Stream duration in seconds (0 = run indefinitely):")
    print("    0        indefinite   |  1800   30 minutes")
    print("    3600     1 hour       |  86400  24 hours")
    print("    604800   7 days")
    print()
    choice = _input("  Duration in seconds [0]: ")
    if not choice:
        return 0
    try:
        return max(0, int(choice))
    except ValueError:
        return 0


def prompt_hours():
    print()
    choice = _input("  Hours of historical logs to generate [24]: ")
    if not choice:
        return 24
    try:
        return max(1, int(choice))
    except ValueError:
        return 24


def prompt_username_source():
    """Ask the user how to generate usernames. Returns (realistic_names, names_file)."""
    print()
    print("  Username source — how should usernames appear in logs?")
    print("    1. Generated IDs     e.g. rider_48291, traveller_73920   (default)")
    print("    2. Realistic names   e.g. john_smith, sarah.jones92      (requires: pip install faker)")
    print("    3. Custom names file Your own list of usernames from a file")
    print()
    choice = _input("  Enter number [1]: ")

    if choice == "2":
        return True, None

    if choice == "3":
        while True:
            path_str = _input("  Path to names file: ")
            if not path_str:
                print("  No path entered. Falling back to generated IDs.")
                return False, None
            path = Path(path_str)
            if path.is_file():
                # Quick validation
                try:
                    names = [l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
                    if names:
                        print(f"  Found {len(names)} username(s) in file.")
                        return False, str(path)
                    else:
                        print("  File appears to be empty. Please try another file.")
                except OSError as e:
                    print(f"  Could not read file: {e}")
            else:
                print(f"  File not found: {path_str}")
                retry = _input("  Try again? [Y/n]: ").lower()
                if retry in ("n", "no"):
                    print("  Falling back to generated IDs.")
                    return False, None

    # choice 1 or anything else
    return False, None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = build_parser()
    known, _ = parser.parse_known_args()

    print()
    print(f"  synthetic-log-gen v{VERSION}")
    print("  " + "-" * 36)

    app_key      = known.app          if known.app          else prompt_app()
    traffic_mode = known.traffic_mode if known.traffic_mode else prompt_traffic_mode()
    output_dir   = known.output_dir   if known.output_dir   else prompt_output_dir()
    run_mode     = known.mode         if known.mode         else prompt_run_mode()

    if run_mode == "stream":
        duration = known.duration if known.duration is not None else prompt_duration()
        hours    = None
    else:
        hours    = known.hours    if known.hours    is not None else prompt_hours()
        duration = None

    # Username source: skip prompt if either flag was passed on CLI
    if known.names_file or known.realistic_names:
        realistic_names = known.realistic_names
        names_file      = known.names_file
    else:
        realistic_names, names_file = prompt_username_source()

    # Summary banner
    if names_file:
        name_src = f"custom file: {names_file}"
    elif realistic_names:
        name_src = "realistic (faker)"
    else:
        name_src = "generated IDs (default)"

    print()
    print("  " + "-" * 36)
    print(f"  App            : {app_key}")
    print(f"  Traffic mode   : {traffic_mode}")
    print(f"  Run mode       : {run_mode}")
    if run_mode == "stream":
        dur_str = f"{duration}s" + (f" ({duration//3600}h {(duration%3600)//60}m)" if duration > 0 else " (indefinite)")
        print(f"  Duration       : {dur_str}")
    else:
        print(f"  Hours          : {hours}h of historical logs")
    print(f"  Output dir     : {output_dir}")
    print(f"  Usernames      : {name_src}")
    if known.local_tz: print("  Timezone       : local")
    if known.verbose:  print("  Verbose        : on")
    print("  " + "-" * 36)

    if traffic_mode == "cruise":
        mode_file = f"/tmp/{app_key}_mode"
        print()
        print("  Cruise mode: auto-switches between all modes every 2-12 min.")
        print(f"  Override:  echo 'burst' > {mode_file}")
        print(f"  Resume:    echo 'cruise' > {mode_file}")
    elif run_mode == "stream":
        mode_file = f"/tmp/{app_key}_mode"
        print()
        print("  Tip: change mode while running:")
        for m in TRAFFIC_MODES:
            print(f"    echo '{m}' > {mode_file}")

    print()
    confirm = _input("  Start? [Y/n]: ").lower()
    if confirm in ("n", "no"):
        print("  Aborted.")
        sys.exit(0)

    # Build argv for the target script
    script_path = APPS[app_key]
    new_argv = [
        str(script_path),
        "--traffic-mode", traffic_mode,
        "--output-dir",   output_dir,
        "--mode",         run_mode,
    ]
    if run_mode == "stream" and duration is not None:
        new_argv += ["--duration", str(duration)]
    if run_mode == "batch" and hours is not None:
        new_argv += ["--hours", str(hours)]
    if names_file:
        new_argv += ["--names-file", names_file]
    elif realistic_names:
        new_argv.append("--realistic-names")
    if known.local_tz:
        new_argv.append("--local-tz")
    if known.verbose:
        new_argv.append("--verbose")
    if known.eps is not None:
        new_argv += ["--eps", str(known.eps)]
    if known.seed is not None:
        new_argv += ["--seed", str(known.seed)]

    sys.argv = new_argv

    spec = importlib.util.spec_from_file_location("__main__", str(script_path))
    mod  = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)


if __name__ == "__main__":
    main()
