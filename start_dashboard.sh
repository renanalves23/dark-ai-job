#!/bin/bash
# Quick start script for Cuts Maker AI Dashboard

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTEND_DIR="$PROJECT_ROOT/frontend"

echo "🚀 Cuts Maker AI - Neural Pipeline Dashboard"
echo "============================================="

# Check if we're in the right directory
if [ ! -f "$PROJECT_ROOT/pipeline.py" ]; then
    echo "❌ Error: Run this script from the project root directory"
    exit 1
fi

# Function to check command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Check dependencies
echo "🔍 Checking dependencies..."

if ! command_exists node; then
    echo "❌ Node.js not found. Please install Node.js 18+"
    exit 1
fi

if ! command_exists npm; then
    echo "❌ npm not found"
    exit 1
fi

if ! command_exists python3; then
    echo "❌ Python 3 not found"
    exit 1
fi

echo "✅ Node.js $(node --version)"
echo "✅ npm $(npm --version)"
echo "✅ Python $(python3 --version)"

# Install frontend dependencies if needed
if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
    echo ""
    echo "📦 Installing frontend dependencies..."
    cd "$FRONTEND_DIR"
    npm install
    echo "✅ Frontend dependencies installed"
fi

# Check Python dependencies
echo ""
echo "🔍 Checking Python dependencies..."
python3 -c "import socketio, aiohttp" 2>/dev/null || {
    echo "📦 Installing Python dependencies..."
    pip install python-socketio aiohttp
    echo "✅ Python dependencies installed"
}

# Start backend in background
echo ""
echo "🚀 Starting backend WebSocket server..."
cd "$PROJECT_ROOT"
python3 backend_server.py --dev &
BACKEND_PID=$!

# Wait for backend to start
sleep 3

# Check if backend started successfully
if ! kill -0 $BACKEND_PID 2>/dev/null; then
    echo "❌ Backend failed to start"
    exit 1
fi

echo "✅ Backend running on http://localhost:8000 (PID: $BACKEND_PID)"

# Start frontend
echo ""
echo "🎨 Starting frontend dev server..."
cd "$FRONTEND_DIR"
npm run dev &
FRONTEND_PID=$!

# Wait for frontend to start
sleep 5

if ! kill -0 $FRONTEND_PID 2>/dev/null; then
    echo "❌ Frontend failed to start"
    kill $BACKEND_PID 2>/dev/null
    exit 1
fi

echo "✅ Frontend running on http://localhost:3000 (PID: $FRONTEND_PID)"

echo ""
echo "============================================="
echo "  DASHBOARD READY"
echo "============================================="
echo "  🌐 Frontend:  http://localhost:3000"
echo "  🔌 Backend:   http://localhost:8000"
echo "  📡 WebSocket: ws://localhost:8000/socket.io/"
echo "  ❤️  Health:    http://localhost:8000/health"
echo "============================================="
echo ""
echo "Press Ctrl+C to stop both servers"

# Trap Ctrl+C
trap "echo ''; echo '🛑 Shutting down...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; wait $BACKEND_PID $FRONTEND_PID 2>/dev/null; echo '✅ Stopped'; exit 0" INT

# Wait for processes
wait $BACKEND_PID $FRONTEND_PID