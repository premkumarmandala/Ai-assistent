"""Minimal OpenAI-compatible server for tests: GET /v1/models, POST /v1/chat/completions (streaming or not)."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeLLM:
    def __init__(self):
        self.reply = "- **First** point\n- Second point"
        self.fail = []  # HTTP status codes to return for the next requests, in order
        self.delay = 0.0  # seconds between streamed chunks
        self.requests = []  # JSON bodies received
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(self))
        self.base_url = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _handler(fake):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _json(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.endswith("/models"):
                models = [{"id": i, "object": "model", "created": 0, "owned_by": "test"}
                          for i in ("fake-small", "models/fake-large")]
                return self._json(200, {"object": "list", "data": models})
            self._json(404, {"error": {"message": "not found"}})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            fake.requests.append(body)
            if fake.fail:
                code = fake.fail.pop(0)
                return self._json(code, {"error": {"message": f"fake error {code}", "type": "test"}})
            if body.get("model") == "missing":
                return self._json(404, {"error": {"message": "model not found", "type": "test"}})
            if not body.get("stream"):
                return self._json(200, {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
                                        "choices": [{"index": 0, "finish_reason": "stop",
                                                     "message": {"role": "assistant", "content": fake.reply}}]})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            try:
                for i, word in enumerate(fake.reply.split(" ")):
                    piece = word if i == 0 else " " + word
                    chunk = {"id": "x", "object": "chat.completion.chunk", "created": 0, "model": body["model"],
                             "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]}
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                    self.wfile.flush()
                    time.sleep(fake.delay)
                self.wfile.write(b"data: [DONE]\n\n")
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # client cancelled the stream

    return Handler
