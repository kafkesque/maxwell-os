#!/usr/bin/env python3
"""prompt_tap.py — a local OpenAI-wire endpoint that RECORDS the exact request a harness child sends.

WHY THIS FILE EXISTS (BUG-1220 / BUG-1221, MEASURED 2026-11-03). The free-tier gate used to decide whether a
child carries repository material by ASKING the child. Three rungs were asked the same declared question from the
same out-of-tree stage: two answered `NONE`, the third answered with a list that included four Maxwell-private
skill names. The question was identical, the birth was identical, and the answers differed — so the answer was a
property of the RESPONDENT, not of the birth path, and a `NONE` filed from it claimed something the instrument
never measured (D-3027/D-3273's shape, one layer below the surface it was supposed to bound).

This tap measures the surface itself: it stands where the provider stands and writes down the bytes. No model is
asked anything, nothing leaves the machine, nothing costs anything, and the same construction always yields the
Same record. `scripts/check_free_tier_delegate.py --probe` composes it into a tri-state verdict.

It imports ONE thing from this repo — pipeline/io_guard.py#safe_write, the single atomic writer (C21/C6) — and
nothing else, so it can still be started by anything that can start python3 and it never reaches the network.

USAGE
  python3 scripts/prompt_tap.py --port 8799 --dir /tmp/maxwell_free_tap     # fixed port, for a human probe
  python3 scripts/prompt_tap.py --port 0 --dir /tmp/maxwell_free_tap        # ephemeral; prints "PORT <n>"
  curl -s -X POST http://127.0.0.1:8799/v1/chat/completions \\
       -H 'Content-Type: application/json' -d '{"messages":[{"role":"system","content":"x"}]}'
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

#: C21/C6: the ONE atomic writer. R5 refused a locally-defined tempfile+replace on 2026-11-03 ("atomic_write is
#: defined locally and is not part of the verified helper list") — and the objection was right: a second
#: implementation of one guarantee is a second thing to keep correct. __file__-relative sys.path keeps the import
#: true whatever working directory the door starts this tap from.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.io_guard import safe_write  # noqa: E402

#: What the tap answers, whatever it is asked. A canned reply makes the probe a measurement of the REQUEST:
#: the child's answer carries no information, and nothing in the verdict depends on a model being articulate.
CANNED_REPLY = "TAP-OK"
#: Written before the response, so a caller can always see what arrived even if the child then fails.
SYSTEM_ROLE = "system"
_counter = [0]
_counter_lock = threading.Lock()


class TapHandler(BaseHTTPRequestHandler):
    """One HTTP handler that records every request body and replies with CANNED_REPLY."""

    protocol_version = "HTTP/1.1"
    log_dir = "/tmp/maxwell_free_tap"

    def log_message(self, *args: object) -> None:
        """Silence the default per-request logging; the capture files are the record."""
        return

    def _send_json(self, payload: dict) -> None:
        """Write one JSON body with an accurate length, so the client does not wait for a close."""
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 (BaseHTTPRequestHandler's spelling)
        """Answer a model listing, because some clients probe it before their first completion."""
        self._send_json({"object": "list", "data": [{"id": "tap-model", "object": "model"}]})

    def do_POST(self) -> None:  # noqa: N802
        """Record the request body, then answer — streamed or not, depending on what was asked for."""
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        with _counter_lock:
            _counter[0] += 1
            seq = _counter[0]
        stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%S%fZ")
        stem = os.path.join(self.log_dir, f"{stamp}_{seq:03d}")
        try:
            request = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            request = {"_unparsed": raw.decode("utf-8", "replace")}
        request["_path"] = self.path
        request["_headers"] = {k: v for k, v in self.headers.items()}
        safe_write(stem + ".json", json.dumps(request, indent=2, sort_keys=True))
        transcript = []
        for message in request.get("messages") or []:
            if isinstance(message, dict):
                transcript.append(f"===== role={message.get('role')} =====\n{message.get('content')}\n")
        tools = request.get("tools") or []
        transcript.append(f"===== tools: {len(tools)} =====\n")
        for tool in tools:
            function = (tool or {}).get("function") or {}
            transcript.append(f"{function.get('name')}\n")
        safe_write(stem + ".txt", "".join(transcript))

        if request.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            for chunk in (
                {"id": "tap", "object": "chat.completion.chunk", "created": 0, "model": "tap-model",
                 "choices": [{"index": 0, "delta": {"role": "assistant", "content": CANNED_REPLY},
                              "finish_reason": None}]},
                {"id": "tap", "object": "chat.completion.chunk", "created": 0, "model": "tap-model",
                 "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
            ):
                self.wfile.write(b"data: " + json.dumps(chunk).encode() + b"\n\n")
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
            self.close_connection = True
            return

        self._send_json({
            "id": "tap", "object": "chat.completion", "created": 0, "model": "tap-model",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": CANNED_REPLY},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })


def serve(port: int, directory: str) -> ThreadingHTTPServer:
    """Bind the tap (port 0 asks the OS for a free one) and announce the port it actually got."""
    os.makedirs(directory, exist_ok=True)
    TapHandler.log_dir = directory
    server = ThreadingHTTPServer(("127.0.0.1", port), TapHandler)
    print(f"PORT {server.server_address[1]}", flush=True)
    return server


def main() -> int:
    """Run the tap until it is killed. The port announcement is the only thing on stdout."""
    parser = argparse.ArgumentParser(description="record the exact request a harness child sends")
    parser.add_argument("--port", type=int, default=8799,
                        help="0 asks the OS for a free port (the caller reads 'PORT <n>' from stdout)")
    parser.add_argument("--dir", default="/tmp/maxwell_free_tap", help="where request captures are written")
    args = parser.parse_args()
    server = serve(args.port, args.dir)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
