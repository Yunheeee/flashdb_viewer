# -*- coding: utf-8 -*-
"""
FlashDB KVDB Viewer - Web UI for browsing FlashDB KVDB binary files
No external dependencies required (uses Python stdlib only).

Usage:
    python flashdb_viewer.py                  # Start on port 5000
    python flashdb_viewer.py --port 8080      # Custom port
    python flashdb_viewer.py --path /data/db  # Custom DB directory
"""

from __future__ import print_function
import os
import sys
import json
import argparse
import mimetypes
import posixpath
import shutil
import socket
import tempfile

# Try to import parser functions
from flashdb_parser import (
    parse_sector, find_fdb_files, get_value_str, get_value_hex,
)

# Default DB path (current directory)
DEFAULT_DB_PATH = os.path.dirname(os.path.abspath(__file__))


def load_sectors(db_path):
    """Load and parse all sectors from the given path."""
    if os.path.isfile(db_path):
        files = [db_path]
    elif os.path.isdir(db_path):
        files = find_fdb_files(db_path)
    else:
        return [], ["Path not found: %s" % db_path]

    sectors = []
    errors = []
    for filepath in files:
        try:
            with open(filepath, "rb") as f:
                raw = f.read()
            data = bytearray(raw)
            sector = parse_sector(data, os.path.basename(filepath))
            sectors.append(sector)
        except ValueError as e:
            errors.append("Failed to parse %s: %s" % (filepath, e))

    return sectors, errors


def sector_to_dict(sector):
    """Convert a sector object to a JSON-serializable dict."""
    return {
        "filename": sector["filename"],
        "file_size": sector["file_size"],
        "store_status": sector["store_status"],
        "dirty_status": sector["dirty_status"],
        "combined_next_sector": sector["combined"] if sector["combined"] >= 0 else None,
        "kv_count": len(sector["kv_entries"]),
        "kv_entries": [
            {
                "offset": "0x%04X" % entry["offset"],
                "status": entry["status"],
                "name": entry["name"],
                "value": get_value_str(entry),
                "value_hex": get_value_hex(entry),
                "value_len": entry["value_len"],
                "total_len": entry["total_len"],
                "crc32": "0x%08X" % entry["crc32"],
            }
            for entry in sector["kv_entries"]
        ],
    }


# =============================================================================
# HTTP Server (stdlib only - no Flask dependency)
# =============================================================================

if sys.version_info[0] >= 3:
    # Python 3
    from http.server import HTTPServer, BaseHTTPRequestHandler
    from urllib.parse import urlparse, parse_qs
    PY2 = False
else:
    # Python 2
    from BaseHTTPServer import HTTPServer, BaseHTTPRequestHandler
    from urlparse import urlparse, parse_qs
    PY2 = True


class FlashDBHandler(BaseHTTPRequestHandler):

    # Templates directory
    TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
    STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

    def log_message(self, format, *args):
        """Override to add timestamp."""
        sys.stderr.write("[FlashDB] %s\n" % (format % args))

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query) if parsed.query else {}

        # Route: API endpoints
        if path == "/api/sectors":
            self._handle_api_sectors(params)
        elif path == "/api/export":
            self._handle_api_export(params)
        elif path == "/":
            self._handle_static("index.html")
        elif path.startswith("/static/"):
            self._handle_static(posixpath.basename(path))
            if not posixpath.basename(path):
                self._send_error(404, "Not Found")
        else:
            self._send_error(404, "Not Found")

    def _handle_static(self, filename):
        """Serve static files or templates."""
        # Check static dir first, then templates dir
        filepath = os.path.join(self.STATIC_DIR, filename)
        if not os.path.isfile(filepath):
            filepath = os.path.join(self.TEMPLATE_DIR, filename)

        if not os.path.isfile(filepath):
            self._send_error(404, "File not found: %s" % filename)
            return

        mime_type, _ = mimetypes.guess_type(filename)
        if mime_type is None:
            mime_type = "application/octet-stream"

        try:
            with open(filepath, "rb") as f:
                content = f.read()

            # For HTML templates, do not attempt any server-side rendering
            self._send_response(200, content, mime_type)
        except IOError:
            self._send_error(500, "Error reading file")

    def _handle_api_sectors(self, params):
        """GET /api/sectors - return parsed sector data as JSON."""
        db_path = self._get_param(params, "path", DEFAULT_DB_PATH)
        sectors, errors = load_sectors(db_path)

        result = {
            "db_path": db_path,
            "sector_count": len(sectors),
            "sectors_with_data": sum(1 for s in sectors if s["kv_entries"]),
            "total_kv_entries": sum(len(s["kv_entries"]) for s in sectors),
            "sectors": [sector_to_dict(s) for s in sectors],
            "errors": errors,
        }
        data = json.dumps(result)
        self._send_response(200, data, "application/json")

    def _handle_api_export(self, params):
        """GET /api/export - download full export as JSON."""
        db_path = self._get_param(params, "path", DEFAULT_DB_PATH)
        sectors, errors = load_sectors(db_path)

        export_data = {
            "db_path": db_path,
            "sectors": [sector_to_dict(s) for s in sectors],
            "errors": errors,
        }

        data = json.dumps(export_data, indent=2)
        self._send_response(
            200, data, "application/json",
            extra_headers={
                "Content-Disposition": 'attachment; filename="flashdb_export.json"',
            }
        )

    def _get_param(self, params, key, default=None):
        """Get query parameter value."""
        if key in params and params[key]:
            val = params[key][0]
            if PY2:
                return val.decode("utf-8") if isinstance(val, str) else val
            return val
        return default

    def _send_response(self, status, body, content_type,
                       extra_headers=None):
        """Send HTTP response."""
        if isinstance(body, unicode if PY2 else str):
            body = body.encode("utf-8") if PY2 else body.encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, status, message):
        """Send error response."""
        body = json.dumps({"error": message})
        self._send_response(status, body, "application/json")


def main():
    parser = argparse.ArgumentParser(
        description="FlashDB KVDB Viewer - Web UI for browsing FlashDB data",
    )
    parser.add_argument(
        "--port", type=int, default=5000,
        help="Port to run the server on (default: 5000)"
    )
    parser.add_argument(
        "--host", default="127.0.0.1",
        help="Host to bind to (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--path", default=DEFAULT_DB_PATH,
        help="Path to FlashDB files or directory"
    )
    args = parser.parse_args()

    global DEFAULT_DB_PATH
    DEFAULT_BASE = os.path.abspath(args.path)

    print("=" * 50)
    print("  FlashDB KVDB Viewer")
    print("=" * 50)
    print("  DB Path: %s" % args.path)
    print("  URL: http://%s:%d" % (args.host, args.port))
    print("=" * 50)

    server = HTTPServer((args.host, args.port), FlashDBHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    main()
