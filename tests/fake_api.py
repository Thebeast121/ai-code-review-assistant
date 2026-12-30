"""A local stand-in for the Claude API, so tests run the real SDK without credentials or cost.

Run `python tests/fake_api.py` to try the app against canned findings on port 8799.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def finding(**overrides):
    base = {
        "file": "app.py", "line": 2, "severity": "high", "category": "bug",
        "title": "Division by zero on an empty list",
        "explanation": "average([]) divides by len([]), which is 0, and raises ZeroDivisionError.",
        "suggestion": "Return early:\n```python\nif not values:\n    return 0\n```",
    }
    return {**base, **overrides}


class FakeAPI:
    def __init__(self, port=0):
        self.requests = []
        self.status = 200
        self.stop_reason = "end_turn"
        self.reply = {"summary": "Computes an average.", "findings": [finding()]}
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                api.requests.append((json.loads(self.rfile.read(length)), dict(self.headers)))
                if api.status != 200:
                    body = json.dumps(
                        {"type": "error", "error": {"type": "api_error", "message": "fake failure"}}
                    ).encode()
                    self.send_response(api.status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for event in api.events():
                    self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def events(self):
        text = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        usage = {"input_tokens": 1000, "output_tokens": 1}
        yield {"type": "message_start", "message": {
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
            "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}}
        yield {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}
        for i in range(0, len(text), 50):
            yield {"type": "content_block_delta", "index": 0,
                   "delta": {"type": "text_delta", "text": text[i:i + 50]}}
        yield {"type": "content_block_stop", "index": 0}
        yield {"type": "message_delta", "delta": {"stop_reason": self.stop_reason, "stop_sequence": None},
               "usage": {"output_tokens": 500}}
        yield {"type": "message_stop"}

    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


if __name__ == "__main__":
    fake = FakeAPI(8799)
    fake.reply["findings"].append(finding(
        file="pasted-code", line=3, severity="critical", category="security",
        title="Query built from user input <img src=x onerror=alert(1)>",
        explanation="A name containing a quote changes the query.",
    ))
    print(f"Fake Claude API on {fake.url}", flush=True)
    fake.server.serve_forever()
