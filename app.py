#!/usr/bin/env python3
"""Small local dashboard proxy for a Keylime Verifier.

The browser talks only to this process. Keylime mTLS credentials stay on the
laptop and are never sent to the browser.
"""
import json, os, ssl, urllib.request, urllib.error
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import quote
from dotenv import load_dotenv


BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
HOST = os.getenv("DASHBOARD_HOST", "127.0.0.1")
PORT = int(os.getenv("DASHBOARD_PORT", "8080"))
VERIFIER = os.getenv("KEYLIME_VERIFIER_URL", "https://127.0.0.1:8881").rstrip("/")
API_VERSION = os.getenv("KEYLIME_API_VERSION", "2.1")
CLIENT_CERT = os.getenv("KEYLIME_CLIENT_CERT", "")
CLIENT_KEY = os.getenv("KEYLIME_CLIENT_KEY", "")
CA_CERT = os.getenv("KEYLIME_CA_CERT", "")
VERIFY_TLS = os.getenv("KEYLIME_VERIFY_TLS", "true").lower() not in ("0", "false", "no")
AGENT_UUID = os.getenv("KEYLIME_AGENT_UUID", "").strip()

def tls_context():
    ctx = ssl.create_default_context(cafile=CA_CERT or None)
    if not VERIFY_TLS:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    if CLIENT_CERT:
        ctx.load_cert_chain(CLIENT_CERT, CLIENT_KEY or None)
    return ctx

def keylime_get(path):
    url = f"{VERIFIER}/v{API_VERSION}/{path.lstrip('/')}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, context=tls_context(), timeout=8) as r:
        return json.loads(r.read().decode("utf-8"))

def extract_agents(payload):
    """Normalize common Keylime list response shapes without guessing status."""
    obj = payload.get("results", payload) if isinstance(payload, dict) else payload
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        for key in ("uuids", "agents", "agent_ids"):
            if isinstance(obj.get(key), list):
                return obj[key]
        # Some deployments return an object keyed by UUID.
        if obj and all(isinstance(v, dict) for v in obj.values()):
            out = []
            for k, v in obj.items():
                v.setdefault("agent_id", k)
                out.append(v)
            return out
    return []

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE / "static"), **kwargs)

    def send_json(self, status, data):
        body = json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/config":
            return self.send_json(200, {
                "verifier_url": VERIFIER, "api_version": API_VERSION,
                "agent_uuid_configured": bool(AGENT_UUID),
                "tls_verification": VERIFY_TLS
            })
        if self.path == "/api/health":
            try:
                data = keylime_get("agents")
                return self.send_json(200, {"connected": True, "verifier": VERIFIER,
                                            "api_version": API_VERSION, "response": data})
            except Exception as e:
                return self.send_json(502, {"connected": False, "error": str(e),
                                            "verifier": VERIFIER, "api_version": API_VERSION})
        if self.path == "/api/agents":
            try:
                payload = keylime_get("agents")
                agents = extract_agents(payload)
                # Keylime list APIs may return UUIDs; enrich them with per-agent records.
                normalized = []
                for item in agents:
                    if isinstance(item, str):
                        aid = item
                        try:
                            detail = keylime_get(f"agents/{quote(aid, safe='')}")
                            detail = detail.get("results", detail)
                        except Exception as e:
                            detail = {"lookup_error": str(e)}
                        detail["agent_id"] = aid
                        normalized.append(detail)
                    elif isinstance(item, dict):
                        normalized.append(item)
                if AGENT_UUID and not any(a.get("agent_id") == AGENT_UUID for a in normalized):
                    try:
                        d = keylime_get(f"agents/{quote(AGENT_UUID, safe='')}")
                        d = d.get("results", d); d["agent_id"] = AGENT_UUID
                        normalized.append(d)
                    except Exception:
                        pass
                return self.send_json(200, {"agents": normalized, "raw": payload})
            except Exception as e:
                return self.send_json(502, {"error": str(e), "agents": []})
        if self.path.startswith("/api/agent/"):
            aid = self.path[len("/api/agent/"):].split("?")[0]
            try:
                data = keylime_get(f"agents/{quote(aid, safe='')}")
                return self.send_json(200, data)
            except Exception as e:
                return self.send_json(502, {"error": str(e)})
        return super().do_GET()

    def log_message(self, fmt, *args):
        print("[dashboard]", fmt % args)

if __name__ == "__main__":
    print(f"Dashboard: http://{HOST}:{PORT}")
    print(f"Keylime Verifier: {VERIFIER} (API v{API_VERSION})")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
