#!/usr/bin/env python3
"""
Local proxy server for Ollama API.
This proxy allows Cursor to connect to Ollama via a custom hostname from /etc/hosts.

Usage:
    1. Add to /etc/hosts: 127.0.0.1 ollama-proxy.local
    2. Start this proxy: python ollama_proxy.py (Ollama will start automatically if needed)
    3. Configure Cursor to use: http://ollama-proxy.local:8000/v1
"""

import http.server
import socketserver
import urllib.request
import urllib.parse
import json
import sys
import subprocess
import time
import shutil
import os
from typing import Optional
from datetime import datetime
from pathlib import Path

# Load .env file if it exists
def load_env_file(env_path: str = ".env"):
    """Load environment variables from .env file."""
    env_file = Path(env_path)
    if env_file.exists():
        try:
            with open(env_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    # Skip empty lines and comments
                    if not line or line.startswith("#"):
                        continue
                    # Parse KEY=VALUE format
                    if "=" in line:
                        key, value = line.split("=", 1)
                        key = key.strip()
                        value = value.strip()
                        # Remove quotes if present
                        if value.startswith('"') and value.endswith('"'):
                            value = value[1:-1]
                        elif value.startswith("'") and value.endswith("'"):
                            value = value[1:-1]
                        # Only set if not already in environment
                        if key and key not in os.environ:
                            os.environ[key] = value
        except Exception as e:
            print(f"⚠️  Warning: Failed to load .env file: {e}")

# Load .env file (look in script directory and current directory)
SCRIPT_DIR = Path(__file__).parent.absolute()
load_env_file(str(SCRIPT_DIR / ".env"))
load_env_file(".env")  # Also check current directory

# Configuration
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "localhost")
OLLAMA_PORT = int(os.getenv("OLLAMA_PORT", "11434"))
PROXY_PORT = int(os.getenv("PROXY_PORT", "8000"))
OLLAMA_BASE_URL = f"http://{OLLAMA_HOST}:{OLLAMA_PORT}"

# Authentication Key - can be set via environment variable or default
AUTH_KEY = os.getenv("AUTH_KEY", "/HyLIcna0tRU8be828zVWuOVJ317Rr2s20u5oLVXP3w=")
REQUIRE_AUTH = os.getenv("REQUIRE_AUTH", "true").lower() == "true"

# Logging configuration
LOG_DIR = Path.home() / ".ollama-proxy" / "logs"
LOG_FILE = LOG_DIR / f"proxy-{datetime.now().strftime('%Y%m%d')}.log"
LOG_DIR.mkdir(parents=True, exist_ok=True)


def log_message(message: str, also_print: bool = True):
    """Write message to log file and optionally print to console."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = f"[{timestamp}] {message}\n"
    
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(log_entry)
    except Exception as e:
        # If logging fails, at least try to print
        if also_print:
            print(f"⚠️  Failed to write to log file: {e}")
    
    if also_print:
        print(message)


class OllamaProxyHandler(http.server.SimpleHTTPRequestHandler):
    """HTTP request handler that proxies requests to Ollama."""
    
    def log_message(self, format, *args):
        """Override to provide better logging."""
        message = f"[{self.address_string()}] {format % args}"
        log_message(message, also_print=True)
    
    def _handle_authorization(self):
        """Handle Authorization header - validate against AUTH_KEY."""
        if not REQUIRE_AUTH:
            # If auth is disabled, accept any key
            auth_header = self.headers.get('Authorization', '')
            if auth_header:
                if auth_header.startswith('Bearer '):
                    api_key = auth_header[7:]
                    log_message(f"   Received API key: {api_key[:10]}... (auth disabled)", also_print=True)
            return True
        
        # Require authentication
        auth_header = self.headers.get('Authorization', '')
        
        if not auth_header:
            log_message("   ❌ No Authorization header provided", also_print=True)
            return False
        
        if not auth_header.startswith('Bearer '):
            log_message(f"   ❌ Invalid Authorization format: {auth_header[:50]}...", also_print=True)
            return False
        
        # Extract the API key
        api_key = auth_header[7:]  # Remove 'Bearer ' prefix
        
        # Validate against AUTH_KEY
        if api_key != AUTH_KEY:
            log_message(f"   ❌ Invalid API key: {api_key[:10]}... (expected: {AUTH_KEY[:10]}...)", also_print=True)
            return False
        
        log_message(f"   ✅ Valid API key: {api_key[:10]}...", also_print=True)
        return True
    
    def _send_auth_error(self):
        """Send 401 Unauthorized error response."""
        self.send_response(401)
        self.send_header("Content-Type", "application/json")
        self.send_header("WWW-Authenticate", 'Bearer realm="Ollama Proxy"')
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        
        error_response = {
            "error": {
                "message": "Invalid API key provided",
                "type": "authentication_error",
                "code": "invalid_api_key"
            }
        }
        self.wfile.write(json.dumps(error_response).encode('utf-8'))
    
    def _clean_request_body(self, body_json):
        """Remove parameters that Ollama doesn't support."""
        cleaned = body_json.copy()
        
        # Remove unsupported parameters
        unsupported_params = ['tools', 'tool_choice', 'functions', 'function_call']
        removed = []
        
        for param in unsupported_params:
            if param in cleaned:
                removed.append(param)
                del cleaned[param]
        
        if removed:
            log_message(f"   🧹 Removed unsupported parameters: {', '.join(removed)}", also_print=True)
            log_message(f"   💡 Ollama models don't support function calling/tools", also_print=True)
        
        return cleaned
    
    def _transform_models_response(self, ollama_data):
        """Transform Ollama's /api/tags response to OpenAI's /v1/models format."""
        try:
            # Ollama format: {"models": [{"name": "model:tag", ...}, ...]}
            # OpenAI format: {"object": "list", "data": [{"id": "model", "object": "model", ...}, ...]}
            
            openai_models = []
            if 'models' in ollama_data:
                for model in ollama_data['models']:
                    model_name = model.get('name', '')
                    # Remove :latest or :tag suffix for OpenAI format
                    model_id = model_name.split(':')[0] if ':' in model_name else model_name
                    
                    # Parse created timestamp from modified_at if available
                    created = 0
                    if 'modified_at' in model:
                        try:
                            from datetime import datetime
                            dt = datetime.fromisoformat(model['modified_at'].replace('Z', '+00:00'))
                            created = int(dt.timestamp())
                        except:
                            pass
                    
                    openai_model = {
                        "id": model_id,
                        "object": "model",
                        "created": created,
                        "owned_by": "ollama"
                    }
                    openai_models.append(openai_model)
            
            return {
                "object": "list",
                "data": openai_models
            }
        except Exception as e:
            log_message(f"   Error transforming models response: {e}", also_print=True)
            # Return a basic response if transformation fails
            return {
                "object": "list",
                "data": []
            }
    
    def _proxy_request(self, method, path, body=None):
        """Common method to proxy requests to Ollama."""
        try:
            # Handle Authorization header - validate against AUTH_KEY
            if not self._handle_authorization():
                self._send_auth_error()
                return False
            
            # Map OpenAI API paths to Ollama API paths
            ollama_path = path
            transform_response = False
            
            # Log the full request path for debugging
            log_message(f"📥 Request: {method} {path}", also_print=True)
            log_message(f"   Headers: {dict(self.headers)}", also_print=True)
            
            # Handle paths with or without /v1/ prefix
            # Cursor may send /chat/completions or /v1/chat/completions
            normalized_path = path
            if not path.startswith('/v1/') and path.startswith('/'):
                # Add /v1/ prefix if missing (e.g., /chat/completions -> /v1/chat/completions)
                if path.startswith('/chat/completions') or path.startswith('/completions') or path.startswith('/models'):
                    normalized_path = '/v1' + path
                    log_message(f"   🔧 Normalized path: {path} -> {normalized_path}", also_print=True)
            
            if normalized_path.startswith('/v1/'):
                # Convert OpenAI API format to Ollama format
                if normalized_path.startswith('/v1/models'):
                    ollama_path = '/api/tags'
                    transform_response = True  # Need to transform response format
                elif normalized_path.startswith('/v1/chat/completions'):
                    ollama_path = '/v1/chat/completions'  # Ollama supports this directly
                elif normalized_path.startswith('/v1/completions'):
                    ollama_path = '/v1/completions'  # Ollama supports this directly
                else:
                    # Unknown /v1/ endpoint - log it and try to forward as-is
                    log_message(f"   ⚠️  Unknown /v1/ endpoint: {normalized_path}", also_print=True)
                    log_message(f"   Attempting to forward to Ollama as-is...", also_print=True)
                    ollama_path = normalized_path
            elif path.startswith('/chat/completions'):
                # Handle /chat/completions directly (without /v1/)
                ollama_path = '/v1/chat/completions'
                log_message(f"   🔧 Mapped /chat/completions -> /v1/chat/completions", also_print=True)
            elif path.startswith('/completions'):
                # Handle /completions directly (without /v1/)
                ollama_path = '/v1/completions'
                log_message(f"   🔧 Mapped /completions -> /v1/completions", also_print=True)
            elif path.startswith('/models'):
                # Handle /models directly (without /v1/)
                ollama_path = '/api/tags'
                transform_response = True
                log_message(f"   🔧 Mapped /models -> /api/tags", also_print=True)
            elif not path.startswith('/'):
                # Invalid path
                log_message(f"   ❌ Invalid path format: {path}", also_print=True)
                self.send_response(404)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                error_response = {
                    "error": {
                        "message": f"Path not found: {path}",
                        "type": "invalid_request_error",
                        "code": "404"
                    }
                }
                self.wfile.write(json.dumps(error_response).encode('utf-8'))
                return False
            
            # Forward to Ollama
            ollama_url = f"{OLLAMA_BASE_URL}{ollama_path}"
            log_message(f"   🔄 Proxying {method} {path} -> {ollama_url}", also_print=True)
            
            # Create request
            req = urllib.request.Request(ollama_url, data=body)
            req.add_header("User-Agent", "Ollama-Proxy/1.0")
            
            # Copy relevant headers (but not Authorization since Ollama doesn't need it)
            for header, value in self.headers.items():
                header_lower = header.lower()
                if header_lower in ['content-type', 'accept', 'accept-encoding']:
                    req.add_header(header, value)
            
            # Make request to Ollama
            with urllib.request.urlopen(req, timeout=60) as response:
                self.send_response(response.status)
                
                # Copy response headers
                for header, value in response.headers.items():
                    header_lower = header.lower()
                    if header_lower not in ['connection', 'transfer-encoding', 'content-encoding']:
                        self.send_header(header, value)
                
                # Add CORS headers
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
                
                self.end_headers()
                
                # Read response body
                response_body = response.read()
                
                # Transform response if needed (e.g., /v1/models -> OpenAI format)
                if transform_response and response.status == 200:
                    try:
                        ollama_data = json.loads(response_body.decode('utf-8'))
                        openai_data = self._transform_models_response(ollama_data)
                        response_body = json.dumps(openai_data).encode('utf-8')
                        log_message(f"   Transformed response from Ollama format to OpenAI format", also_print=True)
                    except Exception as e:
                        log_message(f"   Warning: Failed to transform response: {e}", also_print=True)
                        # Return original response if transformation fails
                
                self.wfile.write(response_body)
                
                return True
                
        except urllib.error.HTTPError as e:
            error_body = e.read() if hasattr(e, 'read') else b''
            log_message(f"   ❌ HTTP Error {e.code}: {e.reason}", also_print=True)
            log_message(f"   Requested path: {path}", also_print=True)
            log_message(f"   Ollama path: {ollama_path}", also_print=True)
            if error_body:
                error_text = error_body.decode('utf-8', errors='ignore')[:500]
                log_message(f"   Error body: {error_text}", also_print=True)
            
            # If Ollama returns 404, it might be because the path doesn't exist
            # Try to provide a more helpful error message
            if e.code == 404:
                log_message(f"   💡 Ollama returned 404 for path: {ollama_path}", also_print=True)
                log_message(f"   💡 This might mean:", also_print=True)
                log_message(f"      - The endpoint doesn't exist in Ollama", also_print=True)
                log_message(f"      - The path mapping is incorrect", also_print=True)
                log_message(f"      - Ollama is not running or not accessible", also_print=True)
            
            self.send_response(e.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            
            # Send error response in OpenAI format
            error_response = {
                "error": {
                    "message": e.reason or "Internal server error",
                    "type": "server_error",
                    "code": str(e.code)
                }
            }
            self.wfile.write(json.dumps(error_response).encode('utf-8'))
            return False
            
        except urllib.error.URLError as e:
            log_message(f"   URL Error: {e.reason}", also_print=True)
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            
            error_response = {
                "error": {
                    "message": f"Unable to connect to Ollama: {e.reason}",
                    "type": "connection_error",
                    "code": "502"
                }
            }
            self.wfile.write(json.dumps(error_response).encode('utf-8'))
            return False
            
        except Exception as e:
            log_message(f"   Error: {type(e).__name__}: {e}", also_print=True)
            import traceback
            error_trace = traceback.format_exc()
            log_message(f"   Traceback:\n{error_trace}", also_print=True)
            
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            
            error_response = {
                "error": {
                    "message": str(e),
                    "type": "internal_error",
                    "code": "500"
                }
            }
            self.wfile.write(json.dumps(error_response).encode('utf-8'))
            return False
    
    def do_GET(self):
        """Handle GET requests."""
        # Handle health check endpoint (no auth required)
        if self.path == '/health' or self.path == '/':
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            
            health_info = {
                "status": "ok",
                "proxy": "Ollama Proxy",
                "ollama_url": OLLAMA_BASE_URL,
                "ollama_running": check_ollama_running(),
                "auth_required": REQUIRE_AUTH,
                "auth_key_set": bool(AUTH_KEY)
            }
            self.wfile.write(json.dumps(health_info, indent=2).encode('utf-8'))
            return
        
        self._proxy_request('GET', self.path)
    
    def do_POST(self):
        """Handle POST requests."""
        # Read request body
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length) if content_length > 0 else None
        
        # Process and clean request body
        if body:
            try:
                body_json = json.loads(body.decode('utf-8'))
                
                # Log request body (truncated for readability)
                body_preview = json.dumps(body_json, indent=2)
                if len(body_preview) > 500:
                    log_message(f"   Request body: {body_preview[:500]}...", also_print=True)
                else:
                    log_message(f"   Request body: {body_preview}", also_print=True)
                
                # Remove unsupported parameters that Ollama doesn't support
                cleaned_body = self._clean_request_body(body_json)
                
                # Re-encode the cleaned body
                body = json.dumps(cleaned_body).encode('utf-8')
                
            except json.JSONDecodeError as e:
                log_message(f"   ⚠️  Failed to parse JSON body: {e}", also_print=True)
                # Continue with original body if parsing fails
            except Exception as e:
                log_message(f"   ⚠️  Error processing body: {e}", also_print=True)
                # Continue with original body if processing fails
        
        self._proxy_request('POST', self.path, body)
    
    def do_OPTIONS(self):
        """Handle OPTIONS requests (CORS preflight)."""
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS, HEAD")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Requested-With")
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()
    
    def do_HEAD(self):
        """Handle HEAD requests."""
        self._proxy_request('HEAD', self.path)


def check_ollama_running() -> bool:
    """Check if Ollama is running."""
    try:
        req = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/tags")
        with urllib.request.urlopen(req, timeout=2) as response:
            return response.status == 200
    except:
        return False


def start_ollama() -> bool:
    """Start Ollama service if it's not running."""
    # Check if ollama command exists
    ollama_path = shutil.which("ollama")
    if not ollama_path:
        log_message("❌ Error: 'ollama' command not found in PATH", also_print=True)
        log_message("   Please install Ollama first:", also_print=True)
        log_message("   curl -fsSL https://ollama.ai/install.sh | sh", also_print=True)
        return False
    
    log_message("🔄 Starting Ollama service...", also_print=True)
    try:
        # Start Ollama in the background
        # Use subprocess.Popen with appropriate flags to detach it
        process = subprocess.Popen(
            [ollama_path, "serve"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True
        )
        
        # Wait for Ollama to be ready (check every second, up to 10 seconds)
        log_message("   Waiting for Ollama to start...", also_print=False)
        print("   Waiting for Ollama to start...", end="", flush=True)
        for i in range(10):
            time.sleep(1)
            print(".", end="", flush=True)
            if check_ollama_running():
                print(" ✅")
                log_message("   Ollama started successfully", also_print=False)
                return True
        
        print(" ⚠️")
        log_message("   Warning: Ollama may not have started properly", also_print=True)
        log_message("   The proxy will continue, but requests may fail", also_print=True)
        return False
        
    except Exception as e:
        print(f" ❌")
        log_message(f"   Error starting Ollama: {e}", also_print=True)
        return False


def main():
    """Start the proxy server."""
    # Log startup information
    log_message("=" * 60, also_print=True)
    log_message("Ollama Proxy Server Starting", also_print=True)
    log_message(f"Log file: {LOG_FILE}", also_print=True)
    log_message("=" * 60, also_print=True)
    
    # Check if Ollama is running
    log_message("Checking if Ollama is running...", also_print=True)
    if not check_ollama_running():
        log_message(f"⚠️  Ollama doesn't appear to be running at {OLLAMA_BASE_URL}", also_print=True)
        # Try to start Ollama automatically
        if not start_ollama():
            log_message("   Continuing anyway...", also_print=True)
            log_message("   You may need to start Ollama manually: ollama serve", also_print=True)
    else:
        log_message("✅ Ollama is running", also_print=True)
    
    # Start proxy server
    with socketserver.TCPServer(("", PROXY_PORT), OllamaProxyHandler) as httpd:
        log_message(f"\n🚀 Ollama Proxy Server started", also_print=True)
        log_message(f"   Listening on: http://0.0.0.0:{PROXY_PORT}", also_print=True)
        log_message(f"   Proxying to: {OLLAMA_BASE_URL}", also_print=True)
        log_message(f"   Log file: {LOG_FILE}", also_print=True)
        
        if REQUIRE_AUTH:
            log_message(f"\n🔐 Authentication: ENABLED", also_print=True)
            log_message(f"   AUTH_KEY: {AUTH_KEY[:20]}...{AUTH_KEY[-10:]}", also_print=True)
            log_message(f"\n📝 Configure Cursor Settings:", also_print=True)
            log_message(f"   ✅ API Base URL: http://localhost:{PROXY_PORT}/v1", also_print=True)
            log_message(f"   ✅ API Key: {AUTH_KEY}", also_print=True)
            log_message(f"   ✅ Model: llama2 (or codellama)", also_print=True)
        else:
            log_message(f"\n🔓 Authentication: DISABLED", also_print=True)
            log_message(f"   ⚠️  Accepting any API key", also_print=True)
            log_message(f"\n📝 Configure Cursor Settings:", also_print=True)
            log_message(f"   ✅ API Base URL: http://localhost:{PROXY_PORT}/v1", also_print=True)
            log_message(f"   ✅ API Key: any value", also_print=True)
            log_message(f"   ✅ Model: llama2 (or codellama)", also_print=True)
        
        log_message(f"\n   ⚠️  IMPORTANT: Use 'localhost', NOT 'ollama-proxy.local'", also_print=True)
        log_message(f"   ⚠️  IMPORTANT: Restart Cursor after changing settings", also_print=True)
        log_message(f"\n   Test: curl http://localhost:{PROXY_PORT}/health", also_print=True)
        log_message(f"   Press Ctrl+C to stop\n", also_print=True)
        
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            log_message("\n\n👋 Shutting down proxy server...", also_print=True)
            sys.exit(0)


if __name__ == "__main__":
    main()

