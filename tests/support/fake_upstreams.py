from __future__ import annotations

import json
import threading
import time
from collections import deque
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

DEFAULT_UPCOMING_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Fake AtCoder</title></head>
<body>
<div id="contest-table-upcoming">
  <h3>Upcoming Contests</h3>
  <div class="panel panel-default"><div class="table-responsive">
    <table class="table">
      <thead>
        <tr><th>Start Time</th><th>Contest Name</th><th>Duration</th><th>Rated Range</th></tr>
      </thead>
      <tbody>
        <tr>
          <td><a href="https://www.timeanddate.com/worldclock/fixedtime.html?iso=20990102T2100&amp;p1=248"><time class="fixtime fixtime-full">2099-01-02 21:00:00+0900</time></a></td>
          <td><span aria-hidden="true" title="Algorithm">Ⓐ</span><span>◉</span> <a href="/contests/abc999">Fake AtCoder Beginner Contest 999</a></td>
          <td>01:40</td>
          <td>- 1999</td>
        </tr>
        <tr>
          <td><a href="https://www.timeanddate.com/worldclock/fixedtime.html?iso=20990103T2100&amp;p1=248"><time class="fixtime fixtime-full">2099-01-03 21:00:00+0900</time></a></td>
          <td><span aria-hidden="true" title="Algorithm">Ⓐ</span><span>◉</span> <a href="/contests/arc999">Fake AtCoder Regular Contest 999</a></td>
          <td>02:00</td>
          <td>800 - 2399</td>
        </tr>
      </tbody>
    </table>
  </div></div>
</div>
<div id="contest-table-recent">
  <h3>Recent Contests</h3>
  <table><tbody>
    <tr>
      <td><time>2098-12-26 21:00:00+0900</time></td>
      <td><a href="/contests/abc998">Fake Recent Contest Should Be Ignored</a></td>
      <td>01:40</td>
      <td>- 1999</td>
    </tr>
  </tbody></table>
</div>
</body>
</html>
"""


@dataclass(frozen=True)
class ChatReply:
    body: bytes
    status: int = 200
    content_type: str = "application/json"
    delay: float = 0.0
    drop_connection: bool = False


class _FakeUpstreamsHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], handler: type[BaseHTTPRequestHandler]):
        super().__init__(server_address, handler)
        self.upstreams: FakeUpstreams | None = None


class _FakeUpstreamsHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, format: str, *args: object) -> None:
        return

    @property
    def upstreams(self) -> FakeUpstreams:
        upstreams = self.server.upstreams  # type: ignore[attr-defined]
        assert upstreams is not None
        return upstreams

    def do_POST(self) -> None:
        upstreams = self.upstreams
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_length)
        try:
            parsed_body: Any = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            parsed_body = None

        upstreams.chat_requests.append(
            {
                "path": self.path,
                "headers": {key.lower(): value for key, value in self.headers.items()},
                "json": parsed_body,
                "raw_body": raw_body,
            }
        )

        reply = upstreams.next_chat_reply()
        if reply is None:
            self._respond(
                500,
                b'{"error":{"message":"no queued chat reply"}}',
                "application/json",
            )
            return
        if reply.delay > 0:
            time.sleep(reply.delay)
        if reply.drop_connection:
            self.close_connection = True
            return
        self._respond(reply.status, reply.body, reply.content_type)

    def do_GET(self) -> None:
        upstreams = self.upstreams
        if self.path.startswith("/contests"):
            upstreams.atcoder_requests.append(
                {
                    "path": self.path,
                    "headers": {key.lower(): value for key, value in self.headers.items()},
                }
            )
            self._respond(
                200,
                upstreams.upcoming_html.encode("utf-8"),
                "text/html; charset=utf-8",
            )
            return
        self._respond(404, b"not found", "text/plain; charset=utf-8")

    def _respond(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)


class FakeUpstreams:
    def __init__(self, upcoming_html: str | None = None):
        self._lock = threading.Lock()
        self._chat_replies: deque[ChatReply] = deque()
        self.chat_requests: list[dict[str, Any]] = []
        self.atcoder_requests: list[dict[str, Any]] = []
        self.upcoming_html = upcoming_html or DEFAULT_UPCOMING_HTML
        self._server = _FakeUpstreamsHTTPServer(("127.0.0.1", 0), _FakeUpstreamsHandler)
        self._server.upstreams = self
        self.port = int(self._server.server_address[1])
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="fake-upstreams",
            daemon=True,
        )
        self._started = False

    @property
    def chat_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/chat/completions"

    @property
    def atcoder_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/contests/"

    def start(self) -> None:
        if not self._started:
            self._thread.start()
            self._started = True

    def close(self) -> None:
        if self._started:
            self._server.shutdown()
            self._server.server_close()
            self._thread.join(timeout=5)
            self._started = False

    def queue_chat_json(
        self,
        payload: dict[str, Any],
        *,
        status: int = 200,
        delay: float = 0.0,
        drop_connection: bool = False,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.queue_chat_raw(
            body,
            status=status,
            delay=delay,
            drop_connection=drop_connection,
        )

    def queue_chat_raw(
        self,
        body: bytes | str,
        *,
        status: int = 200,
        content_type: str = "application/json",
        delay: float = 0.0,
        drop_connection: bool = False,
    ) -> None:
        encoded = body.encode("utf-8") if isinstance(body, str) else body
        with self._lock:
            self._chat_replies.append(
                ChatReply(
                    body=encoded,
                    status=status,
                    content_type=content_type,
                    delay=delay,
                    drop_connection=drop_connection,
                )
            )

    def queue_chat_message(
        self,
        content: str | None,
        *,
        tool_calls: list[dict[str, Any]] | None = None,
        status: int = 200,
        delay: float = 0.0,
        drop_connection: bool = False,
    ) -> None:
        message: dict[str, Any] = {"role": "assistant", "content": content}
        if tool_calls is not None:
            message["tool_calls"] = tool_calls
        self.queue_chat_json(
            {"choices": [{"message": message}]},
            status=status,
            delay=delay,
            drop_connection=drop_connection,
        )

    def queue_chat_tool_calls(
        self,
        tool_calls: list[dict[str, Any]],
        *,
        content: str | None = None,
        status: int = 200,
        delay: float = 0.0,
    ) -> None:
        self.queue_chat_message(
            content,
            tool_calls=tool_calls,
            status=status,
            delay=delay,
        )

    def queue_chat_error(self, status: int, message: str = "upstream failure") -> None:
        self.queue_chat_json(
            {"error": {"message": message}},
            status=status,
        )

    def next_chat_reply(self) -> ChatReply | None:
        with self._lock:
            if not self._chat_replies:
                return None
            return self._chat_replies.popleft()
