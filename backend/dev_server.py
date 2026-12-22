"""
Zero-dependency stdlib HTTP server mirroring backend/api.py on 127.0.0.1:8765.

Lets you run the full backend + React UI immediately with Python 3.9+ without
waiting to install FastAPI/uvicorn. Strictly binds to 127.0.0.1 only.
"""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from backend.service import AdvisoryService

ALLOWED_ORIGINS = {
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:4173",
    "http://localhost:4173",
}


def make_handler(service: AdvisoryService):
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            origin = self.headers.get("Origin", "")
            if origin in ALLOWED_ORIGINS:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(raw)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._send_json(200, {"ok": True})

        def _read_body_json(self):
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            qs = parse_qs(parsed.query)
            try:
                if path == "/api/health":
                    self._send_json(200, service.get_health())
                elif path == "/api/dashboard":
                    self._send_json(200, service.get_dashboard())
                elif path == "/api/advice":
                    self._send_json(200, {"cards": service.get_advice_list()})
                elif path.startswith("/api/advice/"):
                    sym = unquote(path.split("/", 3)[3])
                    card = service.get_advice_detail(sym)
                    if not card:
                        self._send_json(404, {"detail": f"{sym.upper()} not in watchlist"})
                    else:
                        self._send_json(200, card)
                elif path == "/api/portfolio":
                    self._send_json(200, service.get_portfolio())
                elif path == "/api/watchlist":
                    self._send_json(200, {"watchlist": service.get_watchlist()})
                elif path == "/api/news":
                    scope = qs.get("scope", [None])[0]
                    sym = qs.get("symbol", [None])[0]
                    self._send_json(200, {"news": service.get_news(scope=scope, symbol=sym)})
                elif path == "/api/journal":
                    limit = min(200, max(1, int(qs.get("limit", ["50"])[0])))
                    sym = qs.get("symbol", [None])[0]
                    self._send_json(200, {"entries": service.get_journal(limit=limit, symbol=sym)})
                elif path == "/api/brokers":
                    self._send_json(200, service.get_broker_status())
                elif path == "/api/nse":
                    self._send_json(200, service.get_nse_feed())
                else:
                    self._send_json(404, {"detail": "Not found"})
            except Exception as exc:
                self._send_json(500, {"detail": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            try:
                body = self._read_body_json()
                if path == "/api/watchlist":
                    self._send_json(200, {"watchlist": service.add_watchlist_item(body)})
                elif path == "/api/portfolio/import-csv":
                    self._send_json(200, service.import_portfolio_csv(str(body.get("csv_text", ""))))
                elif path == "/api/journal/snapshot":
                    ids = service.snapshot_journal()
                    self._send_json(200, {"saved_count": len(ids), "ids": ids})
                else:
                    self._send_json(404, {"detail": "Not found"})
            except ValueError as exc:
                self._send_json(400, {"detail": str(exc)})
            except Exception as exc:
                self._send_json(500, {"detail": str(exc)})

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            try:
                if path.startswith("/api/watchlist/"):
                    sym = unquote(path.split("/", 3)[3])
                    self._send_json(200, {"watchlist": service.remove_watchlist_item(sym)})
                else:
                    self._send_json(404, {"detail": "Not found"})
            except Exception as exc:
                self._send_json(500, {"detail": str(exc)})

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return  # keep console clean

    return Handler


def main() -> None:
    port = int(os.environ.get("PORT", "8765"))
    service = AdvisoryService()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(service))
    print(f"India Advisory Desk (READ-ONLY) API running on http://127.0.0.1:{port}")
    print(f"  Data mode: {service.config.data_mode} | Broker: {service.broker.name}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
