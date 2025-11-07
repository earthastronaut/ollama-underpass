#!/bin/bash
# Verify the Ollama proxy installation and setup

set -e

echo "🔍 Verifying Ollama Proxy Installation..."
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Test 1: Check if Ollama is installed
echo "1. Checking if Ollama is installed..."
if command -v ollama &> /dev/null; then
    echo -e "   ${GREEN}✅ Ollama is installed${NC}"
    ollama --version
else
    echo -e "   ${RED}❌ Ollama is not installed${NC}"
    echo "   Install with: curl -fsSL https://ollama.ai/install.sh | sh"
    exit 1
fi

echo ""

# Test 2: Check if Ollama is running
echo "2. Checking if Ollama service is running..."
if curl -s http://localhost:11434/api/tags > /dev/null 2>&1; then
    echo -e "   ${GREEN}✅ Ollama is running and responding${NC}"
else
    echo -e "   ${YELLOW}⚠️  Ollama is not responding on localhost:11434${NC}"
    echo "   Try running: ollama serve"
    echo "   (The proxy will attempt to start it automatically)"
fi

echo ""

# Test 3: List available models
echo "3. Checking available models..."
MODELS=$(curl -s http://localhost:11434/api/tags 2>/dev/null || echo "")
if [ -n "$MODELS" ] && echo "$MODELS" | grep -q "models"; then
    echo -e "   ${GREEN}✅ Models found:${NC}"
    echo "$MODELS" | python3 -m json.tool 2>/dev/null | grep -A 2 '"name"' || echo "$MODELS"
else
    echo -e "   ${YELLOW}⚠️  No models found or Ollama not running${NC}"
    echo "   Install a model with: ollama pull llama2"
fi

echo ""

# Test 4: Check if proxy script exists
echo "4. Checking if proxy script exists..."
if [ -f "ollama_proxy.py" ]; then
    echo -e "   ${GREEN}✅ ollama_proxy.py found${NC}"
    
    # Check if it's executable
    if [ -x "ollama_proxy.py" ]; then
        echo -e "   ${GREEN}✅ Script is executable${NC}"
    else
        echo -e "   ${YELLOW}⚠️  Script is not executable (this is OK, Python will run it)${NC}"
    fi
else
    echo -e "   ${RED}❌ ollama_proxy.py not found${NC}"
    exit 1
fi

echo ""

# Test 5: Check if proxy is running
echo "5. Checking if proxy is running..."
if curl -s http://localhost:8000/health > /dev/null 2>&1; then
    echo -e "   ${GREEN}✅ Proxy is running on port 8000${NC}"
    
    # Test health endpoint
    HEALTH=$(curl -s http://localhost:8000/health)
    echo "   Health check response:"
    echo "$HEALTH" | python3 -m json.tool 2>/dev/null | head -10 || echo "$HEALTH" | head -5
else
    echo -e "   ${YELLOW}⚠️  Proxy is not running${NC}"
    echo "   Start it with: python3 ollama_proxy.py"
    echo "   Or use: ./run.sh"
fi

echo ""

# Test 6: Check if ngrok is installed (optional)
echo "6. Checking if ngrok is installed (optional, for remote access)..."
if command -v ngrok &> /dev/null; then
    echo -e "   ${GREEN}✅ ngrok is installed${NC}"
    ngrok version
else
    echo -e "   ${YELLOW}⚠️  ngrok is not installed${NC}"
    echo "   Install with: brew install ngrok"
    echo "   (Required only if Cursor blocks localhost connections)"
fi

echo ""

# Test 7: Test proxy endpoints (if proxy is running)
if curl -s http://localhost:8000/health > /dev/null 2>&1; then
    echo "7. Testing proxy endpoints..."
    
    # Test /v1/models endpoint
    AUTH_KEY="${AUTH_KEY:-/HyLIcna0tRU8be828zVWuOVJ317Rr2s20u5oLVXP3w=}"
    MODELS_RESPONSE=$(curl -s -X GET http://localhost:8000/v1/models \
        -H "Authorization: Bearer $AUTH_KEY" 2>/dev/null || echo "")
    
    if echo "$MODELS_RESPONSE" | grep -q '"object"'; then
        echo -e "   ${GREEN}✅ /v1/models endpoint working${NC}"
    else
        echo -e "   ${YELLOW}⚠️  /v1/models endpoint test failed${NC}"
    fi
    
    # Test /v1/chat/completions endpoint
    CHAT_RESPONSE=$(curl -s -X POST http://localhost:8000/v1/chat/completions \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer $AUTH_KEY" \
        -d '{"model":"llama2","messages":[{"role":"user","content":"test"}],"stream":false}' \
        2>/dev/null || echo "")
    
    if echo "$CHAT_RESPONSE" | grep -q "chat.completion"; then
        echo -e "   ${GREEN}✅ /v1/chat/completions endpoint working${NC}"
    else
        echo -e "   ${YELLOW}⚠️  /v1/chat/completions endpoint test failed${NC}"
        echo "   (This is OK if no models are installed)"
    fi
else
    echo "7. Skipping endpoint tests (proxy not running)"
fi

echo ""
echo "📝 Summary:"
echo "   If all checks pass, your installation is ready!"
echo ""
echo "   Next steps:"
echo "   1. Start the proxy: python3 ollama_proxy.py"
echo "   2. Or use: ./run.sh (starts proxy + ngrok)"
echo "   3. Configure Cursor to use: http://localhost:8000/v1"
echo "   4. See README.md for detailed instructions"
echo ""

