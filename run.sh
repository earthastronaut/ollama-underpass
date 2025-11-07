#!/bin/bash
# Run the Ollama proxy server and ngrok tunnel
# This script starts both the proxy and ngrok in the background
# Can be run from any directory

set -e

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROXY_SCRIPT="${SCRIPT_DIR}/ollama_proxy.py"

# Check if proxy script exists
if [ ! -f "$PROXY_SCRIPT" ]; then
    echo "❌ Error: ollama_proxy.py not found at $PROXY_SCRIPT"
    exit 1
fi

echo "🚀 Starting Ollama Proxy and ngrok..."
echo "   Proxy script: $PROXY_SCRIPT"
echo ""

# Check if ngrok is installed
if ! command -v ngrok &> /dev/null; then
    echo "⚠️  ngrok is not installed"
    echo ""
    echo "Install ngrok:"
    echo "  macOS: brew install ngrok"
    echo "  Or download from: https://ngrok.com/download"
    echo ""
    echo "Starting proxy without ngrok..."
    echo ""
    python3 "$PROXY_SCRIPT"
    exit 0
fi

# Check if proxy is already running
if curl -s http://localhost:8000/health > /dev/null 2>&1; then
    echo "⚠️  Proxy is already running on port 8000"
    echo "   Continuing with ngrok setup..."
else
    echo "📦 Starting Ollama proxy in background..."
    python3 "$PROXY_SCRIPT" &
    PROXY_PID=$!
    sleep 3
    
    # Check if proxy started successfully
    if ! curl -s http://localhost:8000/health > /dev/null 2>&1; then
        echo "❌ Failed to start proxy"
        kill $PROXY_PID 2>/dev/null || true
        exit 1
    fi
    echo "✅ Proxy started (PID: $PROXY_PID)"
fi

# Check if ngrok is already running
if pgrep -x "ngrok" > /dev/null; then
    echo "⚠️  ngrok is already running"
    echo "   Killing existing ngrok process..."
    pkill ngrok
    sleep 2
fi

echo ""
echo "🌐 Starting ngrok tunnel..."
echo ""
echo "This will create a public URL that Cursor can access"
echo "The tunnel will forward to your local proxy on port 8000"
echo ""
echo "Press Ctrl+C to stop both proxy and ngrok"
echo ""

# Start ngrok tunnel
ngrok http 8000 --log=stdout

