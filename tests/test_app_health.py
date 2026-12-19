"""Exercise the checker against a temporary server on this computer."""

import subprocess
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from scripts.app_health import check

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "app_health.py"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/slow":
            time.sleep(0.2)
            return
        codes = {"/": 200, "/empty": 204, "/move": 301, "/busy": 503, "/check?id=5": 200}
        self.send_response(codes.get(self.path, 404))
        if self.path == "/move":
            self.send_header("Location", "/")
        self.end_headers()

    def log_message(self, *args):
        pass


class ApplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def test_healthy_statuses(self):
        self.assertEqual(check(self.url), (True, "HTTP 200"))
        self.assertEqual(check(self.url + "/empty"), (True, "HTTP 204"))
        self.assertEqual(check(self.url + "/check?id=5"), (True, "HTTP 200"))

    def test_redirect_and_errors(self):
        for path, status in [("/move", 301), ("/missing", 404), ("/busy", 503)]:
            with self.subTest(path=path):
                self.assertEqual(check(self.url + path), (False, f"HTTP {status}"))

    def test_timeout(self):
        self.assertFalse(check(self.url + "/slow", timeout=0.05)[0])

    def test_unsupported_address(self):
        self.assertFalse(check("file:///tmp")[0])

    def test_command_line_results(self):
        for path, code, message in [("/", 0, "UP HTTP 200"), ("/busy", 1, "DOWN HTTP 503")]:
            result = subprocess.run([sys.executable, str(SCRIPT), self.url + path],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, code)
            self.assertEqual(result.stdout.strip(), message)


if __name__ == "__main__":
    unittest.main()
