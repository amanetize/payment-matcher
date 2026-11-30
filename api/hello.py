"""Hello-world Vercel Python function. Served at /api/hello.

Vercel runs any file in api/ that defines a class named `handler`.
Later, api/match.py will import the matcher engine from engine/.
"""

import json
import platform
from http.server import BaseHTTPRequestHandler


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({
            "message": "Hello from Python on Vercel",
            "python": platform.python_version(),
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)
