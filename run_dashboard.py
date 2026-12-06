#!/usr/bin/env python3
"""
Unified runner for Cuts Maker AI Dashboard
Starts both the backend WebSocket server and frontend dev server.
"""

import subprocess
import sys
import os
import signal
import time
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
FRONTEND_DIR = PROJECT_ROOT / 'frontend'
BACKEND_SCRIPT = PROJECT_ROOT / 'backend_server.py'


def check_dependencies():
    """Check if required dependencies are installed."""
    # Check Node.js
    try:
        result = subprocess.run(['node', '--version'], capture_output=True, text=True)
        if result.returncode != 0:
            print("❌ Node.js not found. Please install Node.js 18+")
            return False
        print(f"✅ Node.js {result.stdout.strip()}")
    except FileNotFoundError:
        print("❌ Node.js not found. Please install Node.js 18+")
        return False
    
    # Check npm
    try:
        result = subprocess.run(['npm', '--version'], capture_output=True, text=True)
        if result.returncode != 0:
            print("❌ npm not found")
            return False
        print(f"✅ npm {result.stdout.strip()}")
    except FileNotFoundError:
        print("❌ npm not found")
        return False
    
    # Check Python dependencies
    try:
        import socketio
        import aiohttp
        print("✅ Python dependencies (socketio, aiohttp)")
    except ImportError as e:
        print(f"❌ Missing Python dependency: {e}")
        print("   Run: pip install python-socketio aiohttp")
        return False
    
    return True


def install_frontend_deps():
    """Install frontend npm dependencies."""
    print("\n📦 Installing frontend dependencies...")
    result = subprocess.run(['npm', 'install'], cwd=FRONTEND_DIR, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"❌ Failed to install frontend deps:\n{result.stderr}")
        return False
    print("✅ Frontend dependencies installed")
    return True


def run_backend(dev_mode=True):
    """Run the backend WebSocket server."""
    cmd = [sys.executable, str(BACKEND_SCRIPT)]
    if dev_mode:
        cmd.append('--dev')
    
    print(f"\n🚀 Starting backend server...")
    print(f"   Command: {' '.join(cmd)}")
    
    proc = subprocess.Popen(
        cmd,
        cwd=PROJECT_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    
    # Print backend output in a thread
    def print_output():
        for line in proc.stdout:
            print(f"[BACKEND] {line.rstrip()}")
    
    thread = threading.Thread(target=print_output, daemon=True)
    thread.start()
    
    # Wait for server to start
    time.sleep(3)
    
    if proc.poll() is not None:
        print("❌ Backend server failed to start")
        return None
    
    print("✅ Backend server running on http://localhost:8000")
    return proc


def run_frontend_dev():
    """Run the frontend Vite dev server."""
    print(f"\n🎨 Starting frontend dev server...")
    
    proc = subprocess.Popen(
        ['npm', 'run', 'dev'],
        cwd=FRONTEND_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    
    # Print frontend output in a thread
    def print_output():
        for line in proc.stdout:
            print(f"[FRONTEND] {line.rstrip()}")
    
    thread = threading.Thread(target=print_output, daemon=True)
    thread.start()
    
    # Wait for server to start
    time.sleep(5)
    
    if proc.poll() is not None:
        print("❌ Frontend dev server failed to start")
        return None
    
    print("✅ Frontend dev server running on http://localhost:3000")
    return proc


def run_frontend_preview():
    """Build and preview frontend production build."""
    print(f"\n🏗️  Building frontend for production...")
    result = subprocess.run(['npm', 'run', 'build'], cwd=FRONTEND_DIR, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"❌ Build failed:\n{result.stderr}")
        return None
    
    print("✅ Frontend built successfully")
    
    print(f"\n🎨 Starting frontend preview server...")
    proc = subprocess.Popen(
        ['npm', 'run', 'preview'],
        cwd=FRONTEND_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    
    def print_output():
        for line in proc.stdout:
            print(f"[FRONTEND] {line.rstrip()}")
    
    thread = threading.Thread(target=print_output, daemon=True)
    thread.start()
    
    time.sleep(3)
    
    if proc.poll() is not None:
        print("❌ Frontend preview server failed to start")
        return None
    
    print("✅ Frontend preview running on http://localhost:4173")
    return proc


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Cuts Maker AI Dashboard Runner')
    parser.add_argument('--mode', choices=['dev', 'prod', 'backend-only', 'frontend-only'], 
                        default='dev', help='Run mode')
    parser.add_argument('--skip-install', action='store_true', help='Skip npm install')
    parser.add_argument('--backend-port', type=int, default=8000, help='Backend port')
    parser.add_argument('--frontend-port', type=int, default=3000, help='Frontend port')
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("  CUTS MAKER AI - NEURAL PIPELINE DASHBOARD")
    print("=" * 60)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Install frontend deps if needed
    if not args.skip_install and args.mode in ['dev', 'prod', 'frontend-only']:
        if not install_frontend_deps():
            sys.exit(1)
    
    processes = []
    
    try:
        if args.mode in ['dev', 'backend-only']:
            backend_proc = run_backend(dev_mode=True)
            if backend_proc:
                processes.append(('backend', backend_proc))
            else:
                sys.exit(1)
        
        if args.mode in ['dev', 'frontend-only']:
            frontend_proc = run_frontend_dev()
            if frontend_proc:
                processes.append(('frontend', frontend_proc))
            else:
                sys.exit(1)
        
        if args.mode == 'prod':
            frontend_proc = run_frontend_preview()
            if frontend_proc:
                processes.append(('frontend', frontend_proc))
            else:
                sys.exit(1)
        
        if not processes:
            print("❌ No processes started")
            sys.exit(1)
        
        print("\n" + "=" * 60)
        print("  DASHBOARD RUNNING")
        print("=" * 60)
        print("  Frontend:  http://localhost:3000 (dev) or http://localhost:4173 (prod)")
        print("  Backend:   http://localhost:8000")
        print("  WebSocket: ws://localhost:8000/socket.io/")
        print("  Health:    http://localhost:8000/health")
        print("=" * 60)
        print("\n  Press Ctrl+C to stop all servers")
        print()
        
        # Wait for interrupt
        while True:
            time.sleep(1)
            # Check if any process died
            for name, proc in processes:
                if proc.poll() is not None:
                    print(f"\n❌ {name} process exited unexpectedly")
                    return
    
    except KeyboardInterrupt:
        print("\n\n🛑 Shutting down...")
    finally:
        for name, proc in processes:
            print(f"  Stopping {name}...")
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        print("✅ All servers stopped")


if __name__ == '__main__':
    main()