from __future__ import annotations

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlparse
import re

from .config import PROCESSED_DIR, PROJECT_ROOT, Settings
from .experiment_store import ExperimentBusy, ExperimentStore
from .storage import read_json


DASHBOARD_DIR = PROJECT_ROOT / "dashboard"


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASHBOARD_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        if urlparse(self.path).path != "/api/experiments":
            self.send_json({"error": "Không tìm thấy API."}, 404)
            return
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != self.headers.get("Host"):
            self.send_json({"error": "Yêu cầu phải đến từ dashboard này."}, 403)
            return
        try:
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("Yêu cầu cần Content-Type application/json.")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise ValueError("Cấu hình trống hoặc quá lớn.")
            payload = json.loads(self.rfile.read(length))
            self.send_json(self.server.experiments.create(payload), 201)
        except ExperimentBusy as error:
            self.send_json({"error": str(error)}, 409)
        except (ValueError, TypeError) as error:
            self.send_json({"error": str(error)}, 400)
        except OSError:
            self.send_json({"error": "Không thể lưu kết quả thí nghiệm trên máy."}, 500)

    def do_GET(self) -> None:  # noqa: N802
        route = urlparse(self.path).path
        if route == "/api/experiments":
            self.send_json(self.server.experiments.history())
            return
        if route.startswith("/api/experiments/"):
            match = re.fullmatch(r"/api/experiments/([a-f0-9]{32})(?:/runs/(\d{1,3}))?", route)
            try:
                if not match:
                    raise FileNotFoundError()
                identifier, index = match.groups()
                payload = (self.server.experiments.load(identifier) if index is None
                           else self.server.experiments.run(identifier, int(index)))
                self.send_json(payload)
            except (OSError, ValueError, KeyError, TypeError):
                self.send_json({"error": "Không tìm thấy kết quả hợp lệ."}, 404)
            return
        mapping = {
            "/api/graph": PROCESSED_DIR / "graph.json",
            "/api/alerts": PROCESSED_DIR / "alerts.json",
            "/api/metrics": PROCESSED_DIR / "metrics.json",
            "/api/scenario": PROCESSED_DIR / "scenario.json",
            "/api/source": PROCESSED_DIR / "source.json",
        }
        if route in mapping:
            fallback = [] if route == "/api/alerts" else None if route in {"/api/source", "/api/scenario"} else {}
            payload = read_json(mapping[route], fallback)
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if route == "/health":
            body = b'{"status":"ok"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        # Local code changes must not leave a cached script paired with new HTML.
        del self.headers["If-Modified-Since"]
        super().do_GET()

    def log_message(self, format: str, *args) -> None:
        print(f"[dashboard] {format % args}")


def serve(host: str | None = None, port: int | None = None) -> None:
    settings = Settings.from_env()
    address = (host or settings.dashboard_host, port or settings.dashboard_port)
    server = ThreadingHTTPServer(address, DashboardHandler)
    server.experiments = ExperimentStore(PROJECT_ROOT / "data" / "results" / "experiments")
    print(f"RiskFlow dashboard: http://{address[0]}:{address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

