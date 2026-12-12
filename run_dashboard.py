#!/usr/bin/env python3
"""Unified runner for Cuts Maker AI Dashboard (FastAPI REST + SSE + Vite)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

PROJECT_ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
VENV_PYTHON = PROJECT_ROOT / ".venv" / "bin" / "python"

# Ensure Homebrew is in PATH for ffmpeg and other tools
HOMEBREW_PATH = "/opt/homebrew/bin"


def resolve_python() -> str:
    if VENV_PYTHON.exists():
        return str(VENV_PYTHON)
    return sys.executable


def _load_dotenv_defaults(env: dict[str, str], env_path: Path) -> None:
    """Populate missing env keys from .env without overriding shell environment."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in env and value:
            env[key] = value


def get_env_with_homebrew() -> dict[str, str]:
    """Get environment with Homebrew PATH prepended and .env defaults loaded."""
    env = os.environ.copy()
    _load_dotenv_defaults(env, PROJECT_ROOT / ".env")
    if HOMEBREW_PATH not in env.get("PATH", ""):
        env["PATH"] = f"{HOMEBREW_PATH}:{env.get('PATH', '')}"
    return env


def stream_process_output(proc: subprocess.Popen[str], prefix: str) -> None:
    if proc.stdout is None:
        return
    for line in proc.stdout:
        print(f"[{prefix}] {line.rstrip()}", flush=True)


def start_backend(python_bin: str, port: int, reload_enabled: bool) -> subprocess.Popen[str]:
    cmd = [
        python_bin,
        "-m",
        "uvicorn",
        "src.web:create_app",
        "--factory",
        "--host",
        "0.0.0.0",
        "--port",
        str(port),
    ]
    if reload_enabled:
        cmd.extend(["--reload", "--reload-dir", "src"])

    proc = subprocess.Popen(
        cmd,
        cwd=PROJECT_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=get_env_with_homebrew(),
    )
    threading.Thread(target=stream_process_output, args=(proc, "BACKEND"), daemon=True).start()
    return proc


def start_frontend_dev(port: int) -> subprocess.Popen[str]:
    proc = subprocess.Popen(
        ["npm", "run", "dev", "--", "--port", str(port)],
        cwd=FRONTEND_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=get_env_with_homebrew(),
    )
    threading.Thread(target=stream_process_output, args=(proc, "FRONTEND"), daemon=True).start()
    return proc


def build_frontend() -> None:
    print("Building frontend production bundle...")
    subprocess.run(["npm", "run", "build"], cwd=FRONTEND_DIR, check=True, env=get_env_with_homebrew())


def main() -> None:
    parser = argparse.ArgumentParser(description="Cuts Maker AI Dashboard Runner")
    parser.add_argument(
        "--mode",
        choices=("dev", "prod", "backend-only", "frontend-only"),
        default="dev",
        help="Execution mode (default: dev)",
    )
    parser.add_argument("--backend-port", type=int, default=8000, help="Backend HTTP port")
    parser.add_argument("--frontend-port", type=int, default=3000, help="Frontend Vite dev port")
    args = parser.parse_args()

    python_bin = resolve_python()
    processes: list[tuple[str, subprocess.Popen[str]]] = []

    try:
        if args.mode in ("dev", "frontend-only", "prod") and not (FRONTEND_DIR / "node_modules").exists():
            print("Installing frontend dependencies...")
            subprocess.run(["npm", "install"], cwd=FRONTEND_DIR, check=True, env=get_env_with_homebrew())

        if args.mode == "prod":
            build_frontend()
            backend = start_backend(python_bin, port=args.backend_port, reload_enabled=False)
            processes.append(("backend", backend))
            print(f"\nProduction Dashboard ready at http://localhost:{args.backend_port}")
        else:
            if args.mode in ("dev", "backend-only"):
                backend = start_backend(python_bin, port=args.backend_port, reload_enabled=True)
                processes.append(("backend", backend))
            if args.mode in ("dev", "frontend-only"):
                frontend = start_frontend_dev(port=args.frontend_port)
                processes.append(("frontend", frontend))

            time.sleep(1.5)
            print("\nCuts Maker AI Dashboard running:")
            if args.mode in ("dev", "frontend-only"):
                print(f"  Frontend: http://localhost:{args.frontend_port}")
            if args.mode in ("dev", "backend-only"):
                print(f"  Backend:  http://localhost:{args.backend_port}/api/health")

        while True:
            time.sleep(1.0)
            for name, proc in processes:
                code = proc.poll()
                if code is not None:
                    raise RuntimeError(f"{name} exited with code {code}")
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        for _name, proc in processes:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    main()
