"""
hostname_check.py — Hostname detection, confirmation, and change detection.

Behaviour:
  - Detects system hostname via socket.getfqdn() — no manual override.
  - On first run (or if hostname changed): prompts user to confirm.
    If declined: prints hostnamectl instructions and exits.
  - On every subsequent run: silently compares current hostname to cached.
    If changed: halts with a clear error showing old vs new hostname.
  - Cache file: .synthetic_hostname in the output directory.

Call get_confirmed_hostname(output_dir) from your main script.
Returns the confirmed hostname string.
"""

import socket
import sys
from pathlib import Path


def _get_system_hostname():
    """Return FQDN, fall back to short hostname."""
    fqdn = socket.getfqdn()
    short = socket.gethostname()
    return fqdn if fqdn and fqdn != "localhost" else short


def _cache_path(output_dir):
    return Path(output_dir) / ".synthetic_hostname"


def _read_cached_hostname(output_dir):
    path = _cache_path(output_dir)
    if path.exists():
        try:
            return path.read_text(encoding="utf-8").strip()
        except OSError:
            return None
    return None


def _write_cached_hostname(output_dir, hostname):
    path = _cache_path(output_dir)
    try:
        path.write_text(hostname, encoding="utf-8")
    except OSError as e:
        print(f"[HOSTNAME] Warning: could not cache hostname: {e}")


def _prompt_confirm(hostname):
    """Ask user to confirm hostname. Returns True if confirmed."""
    short = socket.gethostname()
    fqdn = socket.getfqdn()
    print("\n=============================")
    print(" HOSTNAME CHECK")
    print("=============================")
    print(f"  Detected hostname : {short}")
    print(f"  FQDN              : {fqdn}")
    print(f"  Used in logs      : {hostname}")
    print()
    print("  This hostname will appear in ALL synthetic log entries.")
    print("  It must match your OS hostname for Elastic correlation to work.")
    print()
    try:
        answer = input("  Is this correct? (y/n): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = "n"
    print("=============================")
    return answer == "y"


def _print_hostname_change_instructions(hostname):
    print()
    print("  To change your hostname on Linux:")
    print(f"    sudo hostnamectl set-hostname <new-hostname>")
    print(f"    verify: hostnamectl")
    print()
    print("  Re-run this script after changing the hostname.")
    print()


def get_confirmed_hostname(output_dir):
    """
    Get the confirmed system hostname.
    - First run or hostname changed: prompts user.
    - Subsequent runs: silent check against cache.
    Returns confirmed hostname string.
    """
    current = _get_system_hostname()
    cached = _read_cached_hostname(output_dir)

    if cached is None:
        # First run — prompt
        confirmed = _prompt_confirm(current)
        if not confirmed:
            print("\n[HOSTNAME CHECK] Exiting — hostname not confirmed.")
            _print_hostname_change_instructions(current)
            sys.exit(0)
        _write_cached_hostname(output_dir, current)
        print(f"[HOSTNAME OK] Using: {current}\n")
        return current

    if current != cached:
        # Hostname changed since last confirmed run
        print(f"\n[SILENT CHECK FAILED] Hostname changed since last confirmed run.")
        print(f"  Previous : {cached}")
        print(f"  Current  : {current}")
        print()
        print("  All synthetic logs use the system hostname for Elastic correlation.")
        print("  Re-run the script to confirm the new hostname, or revert:")
        print(f"    sudo hostnamectl set-hostname {cached}")
        print()
        sys.exit(1)

    return current
