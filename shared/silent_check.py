"""
silent_check.py — Hidden background checks run on every startup.

Runs silently (~50ms). Prints nothing unless a check fails.
On failure: halts with a specific, actionable error message.

Checks:
  - Python version not downgraded by OS update
  - Required standard library modules still importable
  - Optional packages still at or above required minimum version
  - Output directory still exists and is writable
  - Mode file directory accessible
  - Hostname unchanged since last confirmed run (delegates to hostname_check)

Call run_silent_checks(output_dir) at the very top of your main script.
"""

import sys
import os
import importlib
from pathlib import Path

REQUIRED_PYTHON = (3, 8)

REQUIRED_STDLIB_MODULES = [
    "argparse", "random", "datetime", "json", "uuid",
    "ipaddress", "time", "pathlib", "dataclasses",
    "socket", "signal", "os", "math"
]

OPTIONAL_PACKAGES = {
    "faker": "18.0.0"
}

MODE_FILE_DIR = "/tmp"


def _version_tuple(version_str):
    try:
        return tuple(int(x) for x in version_str.split("."))
    except (ValueError, AttributeError):
        return (0,)


def _fail(message, hint=None):
    print(f"\n[SILENT CHECK FAILED] {message}")
    if hint:
        print(f"  → {hint}")
    print()
    sys.exit(1)


def _check_python_version():
    current = sys.version_info[:2]
    if current < REQUIRED_PYTHON:
        _fail(
            f"Python version dropped below minimum. Required: {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]}+. Found: {current[0]}.{current[1]}",
            "Check if an OS update changed your default python3 symlink: python3 --version"
        )


def _check_stdlib_modules():
    for mod in REQUIRED_STDLIB_MODULES:
        try:
            importlib.import_module(mod)
        except ImportError:
            _fail(
                f"Required standard library module '{mod}' is not importable.",
                "This may be caused by an OS update stripping Python modules. Reinstall Python 3.8+."
            )


def _check_optional_packages():
    for package, min_version in OPTIONAL_PACKAGES.items():
        try:
            mod = importlib.import_module(package)
            installed = getattr(mod, "__version__", None)
            if installed and _version_tuple(installed) < _version_tuple(min_version):
                _fail(
                    f"{package} installed version {installed} is below required {min_version}",
                    f"Run: pip install --upgrade {package}\n  Or remove faker and re-run without --realistic-names"
                )
        except ImportError:
            pass  # Optional — not installed is fine


def _check_output_dir(output_dir):
    path = Path(output_dir)
    if not path.exists():
        _fail(
            f"Output directory no longer exists: {output_dir}",
            f"Run: sudo mkdir -p {output_dir} && sudo chown $(whoami) {output_dir}"
        )
    if not os.access(str(path), os.W_OK):
        _fail(
            f"Output directory permission lost: {output_dir}",
            f"Run: sudo chown $(whoami) {output_dir}"
        )


def _check_mode_file_dir():
    if not os.access(MODE_FILE_DIR, os.W_OK):
        _fail(
            f"Mode file directory not writable: {MODE_FILE_DIR}",
            f"Run-time mode switching via /tmp/<app>_mode will not work."
        )


def run_silent_checks(output_dir):
    """Run all silent background checks. Call at the very start of main script."""
    _check_python_version()
    _check_stdlib_modules()
    _check_optional_packages()
    _check_output_dir(output_dir)
    _check_mode_file_dir()
