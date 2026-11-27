#!/usr/bin/env python3
"""One-command local launcher. Uses only Python's standard library to bootstrap."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent


def environment_python(directory):
    return directory / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def dependency_fingerprint(root=ROOT):
    digest = hashlib.sha256()
    for filename in ("pyproject.toml", "requirements.txt"):
        digest.update((root / filename).read_bytes())
    digest.update(f"{sys.version_info[:2]}:{sys.platform}".encode())
    return digest.hexdigest()


def prepare(root=ROOT, reinstall=False):
    directory = root / ".venv"
    python = environment_python(directory)
    if not python.exists():
        print("Creating the project's .venv environment…", flush=True)
        venv.EnvBuilder(with_pip=True).create(directory)
    version_check = subprocess.run([str(python), "-c",
        "import sys; sys.exit(0 if (3, 11) <= sys.version_info[:2] <= (3, 12) else 1)"], cwd=root)
    if version_check.returncode:
        raise RuntimeError("The existing .venv uses an unsupported Python. Rename it, then rerun with Python 3.11 or 3.12.")
    marker = directory / ".vibelens-dependencies.json"
    expected = dependency_fingerprint(root)
    try:
        current = json.loads(marker.read_text()).get("fingerprint")
    except (OSError, ValueError, AttributeError):
        current = None
    if reinstall or current != expected:
        # uv-created environments may exist without pip; ensurepip is offline.
        result = subprocess.run([str(python), "-m", "pip", "--version"], cwd=root,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode:
            subprocess.run([str(python), "-m", "ensurepip", "--upgrade"], cwd=root, check=True)
        print("Installing pinned dependencies. The first setup may take several minutes…", flush=True)
        subprocess.run([str(python), "-m", "pip", "--disable-pip-version-check", "install",
                        "-r", str(root / "requirements.txt")], cwd=root, check=True)
        marker.write_text(json.dumps({"fingerprint": expected}) + "\n")
    return python


def main():
    parser = argparse.ArgumentParser(description="Set up and launch VibeLens locally; no activation needed")
    parser.add_argument("--install-only", action="store_true", help="Prepare dependencies without starting the server")
    parser.add_argument("--reinstall", action="store_true", help="Recheck/install dependencies even if unchanged")
    parser.add_argument("--port", type=int, default=8501)
    parser.add_argument("--no-browser", action="store_true", help="Start without automatically opening a browser")
    args = parser.parse_args()
    if not (3, 11) <= sys.version_info[:2] <= (3, 12):
        parser.exit(2, "Use Python 3.11 or 3.12: python3.11 run.py (Windows: py -3.11 run.py).\n")
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    try:
        python = prepare(reinstall=args.reinstall)
        if args.install_only:
            print("Setup complete. Run this command again without --install-only to open VibeLens.")
            return 0
        print(f"Opening http://localhost:{args.port} — Ctrl+C stops the application.", flush=True)
        # CPU inference is local; a model download occurs only on first actual model use.
        return subprocess.call([str(python), "-m", "streamlit", "run", str(ROOT / "app.py"),
            "--server.address", "127.0.0.1", "--server.port", str(args.port),
            "--server.headless", "true" if args.no_browser else "false"], cwd=ROOT)
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        if isinstance(error, RuntimeError):
            print(str(error), file=sys.stderr)
        print(f"Setup/start failed ({type(error).__name__}). Check the preceding output, internet access, "
              "and Python's venv/pip support, then rerun with --reinstall.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
