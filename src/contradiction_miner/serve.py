"""``contradiction-miner serve``: view generated reports on http://127.0.0.1 only."""

from __future__ import annotations

import functools
import http.server
from pathlib import Path

from .html import CSP


class _Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def list_directory(self, path):  # type: ignore[override]
        self.send_error(404, "Directory listing disabled")
        return None

    def log_message(self, format: str, *args: object) -> None:
        pass


def serve(directory: str | Path, port: int = 8765, open_browser: bool = False) -> None:
    root = Path(directory).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"not a directory: {root}")
    handler = functools.partial(_Handler, directory=str(root))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as httpd:
        url = f"http://127.0.0.1:{httpd.server_address[1]}/tension-map.html"
        print(f"Serving {root} at {url} (127.0.0.1 only, Ctrl+C to stop)")
        if open_browser:
            import webbrowser

            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")
