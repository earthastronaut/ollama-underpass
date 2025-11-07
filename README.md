# Ollama Proxy for Cursor

A local proxy server that allows Cursor IDE to connect to Ollama (local LLM) via an OpenAI-compatible API.

## Quick Start

1. **Install Ollama:**
   ```bash
   curl -fsSL https://ollama.ai/install.sh | sh
   ollama pull llama2
   ```

2. **Start the proxy:**
   ```bash
   python3 ollama_proxy.py
   ```

3. **Configure Cursor:**
   - Open Cursor Settings (`Cmd + ,`)
   - Navigate to **Features** → **AI** or **Models**
   - Set **API Base URL**: `http://localhost:8000/v1`
   - Set **API Key**: `/HyLIcna0tRU8be828zVWuOVJ317Rr2s20u5oLVXP3w=` (or any value if auth is disabled)
   - Set **Model**: `llama2` (or your installed model)
   - **Restart Cursor**

4. **Verify installation:**
   ```bash
   ./verify.sh
   ```

## Using with ngrok (for remote access)

If Cursor blocks localhost connections, use ngrok to expose the proxy:

```bash
# Start proxy and ngrok together
./run.sh

# Or start separately:
python3 ollama_proxy.py  # Terminal 1
ngrok http 8000          # Terminal 2
```

Then configure Cursor to use the ngrok HTTPS URL (e.g., `https://abc123.ngrok-free.app/v1`).

## Features

- ✅ OpenAI-compatible API endpoint (`/v1/chat/completions`, `/v1/models`)
- ✅ Automatic Ollama service detection and startup
- ✅ Bearer token authentication (configurable)
- ✅ CORS support for web-based clients
- ✅ Request/response logging
- ✅ Health check endpoint (`/health`)

## Configuration

Configuration can be set via environment variables or a `.env` file.

### Using .env File (Recommended)

1. Copy the example file:
   ```bash
   cp .env.example .env
   ```

2. Edit `.env` with your settings:
   ```bash
   # Ollama connection settings
   OLLAMA_HOST=localhost
   OLLAMA_PORT=11434
   
   # Proxy server settings
   PROXY_PORT=8000
   
   # Authentication settings
   AUTH_KEY=your-secret-key-here
   REQUIRE_AUTH=true
   ```

The `.env` file is automatically loaded from the script directory or current directory.

### Environment Variables

You can also set these via environment variables:

- `OLLAMA_HOST`: Ollama hostname (default: `localhost`)
- `OLLAMA_PORT`: Ollama port (default: `11434`)
- `PROXY_PORT`: Proxy server port (default: `8000`)
- `AUTH_KEY`: Bearer token for authentication (default: `/HyLIcna0tRU8be828zVWuOVJ317Rr2s20u5oLVXP3w=`)
- `REQUIRE_AUTH`: Set to `"false"` to disable authentication (default: `"true"`)

### Example

```bash
# Using .env file (recommended)
cp .env.example .env
# Edit .env, then:
python3 ollama_proxy.py

# Or use environment variables
export AUTH_KEY="your-secret-key-here"
export REQUIRE_AUTH="false"
python3 ollama_proxy.py
```

## Scripts

- `ollama_proxy.py` - Main proxy server
- `run.sh` - Start proxy and ngrok together
- `verify.sh` - Verify installation and setup

## Requirements

- Python 3.6+ (uses only standard library)
- Ollama installed and running
- ngrok (optional, for remote access)

## Testing

Test the proxy endpoints:

```bash
# Health check
curl http://localhost:8000/health

# List models
curl -X GET http://localhost:8000/v1/models \
  -H "Authorization: Bearer /HyLIcna0tRU8be828zVWuOVJ317Rr2s20u5oLVXP3w="

# Chat completion
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer /HyLIcna0tRU8be828zVWuOVJ317Rr2s20u5oLVXP3w=" \
  -d '{
    "model": "llama2",
    "messages": [{"role": "user", "content": "Hello!"}],
    "stream": false
  }'
```

## Troubleshooting

### Proxy won't start
- Check if port 8000 is available: `lsof -i :8000`
- Ensure Ollama is installed: `ollama --version`
- Check Ollama is running: `curl http://localhost:11434/api/tags`

### Cursor can't connect
- Verify proxy is running: `curl http://localhost:8000/health`
- Check Cursor settings use exact URL: `http://localhost:8000/v1`
- Restart Cursor after changing settings
- If localhost is blocked, use ngrok: `./run.sh`

### Model not found
- List installed models: `ollama list`
- Install a model: `ollama pull llama2`
- Use exact model name in Cursor settings (no `:latest` suffix)

For more help, see `docs/TROUBLESHOOTING.md`.

## License

MIT
