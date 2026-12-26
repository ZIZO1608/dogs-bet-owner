"""Creating a player's account on the platform, against a local server that answers as in the Agent API document."""

import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tests.test_panel import runner  # sets DATA_DIR

ERROR = {"status": True, "html": "", "result": False, "notification": [{"content": "Not Supported Currency", "status": "error"}]}


@pytest.fixture
def platform():
    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/global/api/UserApi/signIn":
                claims = base64.urlsafe_b64encode(json.dumps({"affiliateId": "77"}).encode()).decode().rstrip("=")
                code, answer = 200, {"status": True, "result": {"accessToken": f"h.{claims}.s", "refreshToken": "r"}}
            else:
                seen.update(path=self.path, body=body, auth=self.headers["Authorization"])
                code, answer = seen["answer"]
            self.send_response(code)
            self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen["info"] = {"agent_base_url": f"http://127.0.0.1:{server.server_port}", "agent_username": "a", "agent_password": "b"}
    yield seen
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("code, answer, ok", [
    (200, {"status": True, "html": "", "result": 1, "notification": []}, True),
    (200, ERROR, False),  # refused, although "status" is true and the HTTP code is 200
    (200, {"status": True, "html": "", "result": "ex", "notification": []}, False),
    (422, ERROR, False),
    (403, ERROR, False),
])
def test_only_a_confirmed_account_is_ready(platform, code, answer, ok):
    platform["answer"] = (code, answer)
    assert runner._register_on_platform(platform["info"], "sami_1", "Passw0rd!x")[0] is ok
    assert platform["path"] == "/global/api/UserApi/registerPlayer" and platform["auth"].startswith("Bearer h.")
    assert platform["body"]["player"]["parentId"] == "77" and platform["body"]["player"]["login"] == "sami_1"
