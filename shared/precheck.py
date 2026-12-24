"""
precheck.py — Visible first-run pre-check for synthetic log generators.

Runs once on first execution. Validates:
  - Python version >= 3.8
  - Output directory exists and is writable
  - Optional packages installed at correct minimum version

Call run_visible_prechecks(output_dir) from your main script on first run.
"""

import sys
import os
from pathlib import Path

REQUIRED_PYTHON = (3, 8)

OPTIONAL_PACKAGES = {
    "faker": "18.0.0"
}


def _version_tuple(version_str):
    """Convert '18.0.0' to (18, 0, 0) for comparison. Standard library only."""
    try:
        return tuple(int(x) for x in version_str.split("."))
    except (ValueError, AttributeError):
        return (0,)


def check_python_version():
    current = sys.version_info[:2]
    if current < REQUIRED_PYTHON:
        print(f"[PRE-CHECK FAILED] Python {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]}+ required.")
        print(f"  Found: Python {current[0]}.{current[1]}")
        print(f"  Install a supported version from: https://www.python.org/downloads/")
        sys.exit(1)
    print(f"[PRE-CHECK OK   ] Python {current[0]}.{current[1]}")


def check_output_dir(output_dir):
    path = Path(output_dir)
    if not path.exists():
        try:
            path.mkdir(parents=True, exist_ok=True)
            print(f"[PRE-CHECK OK   ] Created output directory: {output_dir}")
        except PermissionError:
            print(f"\n[PATH CHECK]")
            print(f"  Output directory : {output_dir}")
            print(f"  Status           : FAILED — Permission denied")
            print(f"")
            print(f"  Script exited. Fix with:")
            print(f"    sudo mkdir -p {output_dir}")
            print(f"    sudo chown $(whoami) {output_dir}")
            print(f"  Then re-run.\n")
            sys.exit(1)
    elif not os.access(str(path), os.W_OK):
        print(f"\n[PATH CHECK]")
        print(f"  Output directory : {output_dir}")
        print(f"  Status           : FAILED — Permission denied")
        print(f"")
        print(f"  Script exited. Fix with:")
        print(f"    sudo chown $(whoami) {output_dir}")
        print(f"  Then re-run.\n")
        sys.exit(1)
    else:
        print(f"[PRE-CHECK OK   ] Output directory accessible: {output_dir}")


def check_optional_packages():
    for package, min_version in OPTIONAL_PACKAGES.items():
        try:
            import importlib
            mod = importlib.import_module(package)
            installed = getattr(mod, "__version__", None)
            if installed:
                if _version_tuple(installed) < _version_tuple(min_version):
                    print(f"[PRE-CHECK WARN ] {package} {installed} is below required {min_version}")
                    print(f"  → Run: pip install --upgrade {package}")
                    print(f"  → Or remove it and re-run without --realistic-names")
                else:
                    print(f"[PRE-CHECK OK   ] Optional: {package} {installed}")
            else:
                print(f"[PRE-CHECK OK   ] Optional: {package} installed (version unknown)")
        except ImportError:
            print(f"[PRE-CHECK INFO ] Optional package '{package}' not installed.")
            print(f"  → Script runs without it. To enable --realistic-names:")
            print(f"  → pip install {package}  (install at your own risk)")


def run_visible_prechecks(output_dir):
    """Run all visible pre-checks. Call on first run before starting log generation."""
    print("\n=============================")
    print(" PRE-CHECK")
    print("=============================")
    check_python_version()
    check_output_dir(output_dir)
    check_optional_packages()
    print("=============================\n")
