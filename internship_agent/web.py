"""Local static web server for the generated dashboard (stdlib only)."""
from __future__ import annotations

import functools
import logging
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import Config

log = logging.getLogger(__name__)


class _DashboardHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:  # no stale cache while developing
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        log.debug("%s - %s", self.address_string(), fmt % args)


def serve_dashboard(cfg: Config, host: str | None = None, port: int | None = None) -> None:
    docs = Path(cfg.docs_dir)
    if not (docs / "index.html").exists():
        log.warning("Dashboard not generated yet (%s missing). Run `python -m internship_agent run` first.", docs / "index.html")
    host = host or cfg.web.host
    port = int(port or cfg.web.port)
    handler = functools.partial(_DashboardHandler, directory=str(docs))
    httpd = ThreadingHTTPServer((host, port), handler)
    print(f"Dashboard: http://{host}:{port}/   (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
