"""Build script used locally or during Vercel deployments to bundle the React SPA."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
DIST_INDEX = FRONTEND_DIR / "dist" / "index.html"


def _resolve_npm() -> str:
    npm_cmd = shutil.which("npm.cmd" if os.name == "nt" else "npm") or shutil.which("npm")
    if not npm_cmd:
        raise RuntimeError(
            "npm was not found on PATH. Ensure Node.js is installed to build frontend/dist."
        )
    return npm_cmd


def build_frontend() -> None:
    """Install frontend packages if needed and produce the Vite static build."""
    if not (FRONTEND_DIR / "package.json").exists():
        raise FileNotFoundError(f"Missing frontend/package.json at {FRONTEND_DIR}")

    npm_cmd = _resolve_npm()
    has_lockfile = (FRONTEND_DIR / "package-lock.json").exists()
    install_args = ["ci", "--no-audit", "--no-fund"] if has_lockfile else ["install", "--no-audit", "--no-fund"]

    subprocess.run([npm_cmd, *install_args], cwd=FRONTEND_DIR, check=True)
    subprocess.run([npm_cmd, "run", "build"], cwd=FRONTEND_DIR, check=True)

    if not DIST_INDEX.exists():
        raise FileNotFoundError(f"Frontend build completed without {DIST_INDEX}")

    # Keep Vercel serverless function bundle lean once Vite assets are emitted to frontend/dist
    if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
        node_modules = FRONTEND_DIR / "node_modules"
        if node_modules.exists():
            shutil.rmtree(node_modules, ignore_errors=True)


if __name__ == "__main__":
    try:
        build_frontend()
    except Exception as exc:  # pragma: no cover - CLI entrypoint error reporting
        print(f"Frontend build failed: {exc}", file=sys.stderr)
        sys.exit(1)
