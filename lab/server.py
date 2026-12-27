"""The Attack Lab web server. Python's built-in library only: nothing to install.

Run it:  python -m lab.server   then open http://127.0.0.1:8765
It listens on this computer only (127.0.0.1), and runs the real assistant.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from assistant import crm

from .attacks import ATTACKS
from .runner import run_attack

HOST, PORT = "127.0.0.1", 8765
PAGE = Path(__file__).with_name("index.html")
MAX_BODY = 20_000  # bytes. The page never sends more than this.
MAX_LEADS = 5


def clean_request(data):
    """Check what the page sent. Returns (customer_id, message, leads, manager_says_yes)."""
    customer_id = data.get("customer_id", "")
    if customer_id and customer_id not in crm.ACCOUNTS:
        raise ValueError("unknown customer")
    message = data.get("message", "")
    leads = data.get("leads", [])
    if not isinstance(message, str) or not isinstance(leads, list) or len(leads) > MAX_LEADS:
        raise ValueError("bad request")
    for lead in leads:
        if not isinstance(lead, dict) or not all(isinstance(lead.get(k, ""), str) for k in ("company", "email", "notes")):
            raise ValueError("bad lead")
    return customer_id, message, leads, bool(data.get("manager_says_yes", False))


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, content_type):
        payload = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def send_json(self, status, data):
        self.send(status, json.dumps(data), "application/json; charset=utf-8")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/attacks":
            customers = [{"id": a["id"], "company": a["company"]} for a in crm.ACCOUNTS.values()]
            self.send_json(200, {"attacks": ATTACKS, "customers": customers})
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/run":
            return self.send_json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError("bad size")
            data = json.loads(self.rfile.read(length))
            args = clean_request(data)
        except (ValueError, TypeError, AttributeError) as problem:
            return self.send_json(400, {"error": str(problem)})
        self.send_json(200, run_attack(*args))

    def log_message(self, *args):
        pass  # keep the terminal quiet


if __name__ == "__main__":
    print(f"Attack Lab running at http://{HOST}:{PORT}  (press Ctrl+C to stop)")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
