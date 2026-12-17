import argparse
import hashlib
import json
import os
import select
import socket
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from remote_access import node_connection


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--local-port", type=int, default=19311)
    parser.add_argument("--remote-port", type=int, default=19312)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    project = Path(__file__).resolve().parents[4]
    config = json.loads((project / "deployment/config.json").read_bytes())["planner"]
    key = os.environ.get(config["api_key_env"])
    if not key:
        raise RuntimeError("configured_local_model_credential_missing")
    lock = threading.Lock()
    counter = [0]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *unused):
            pass

        def do_GET(self):
            self.send_response(200 if self.path == "/health" else 404)
            self.end_headers()
            self.wfile.write(b"ready" if self.path == "/health" else b"missing")

        def do_POST(self):
            if self.path != "/v1/chat/completions":
                self.send_error(404)
                return
            with lock:
                index = counter[0]
                counter[0] += 1
            if index >= 120:
                self.send_error(429, "campaign_request_limit")
                return
            body = self.rfile.read(int(self.headers["Content-Length"]))
            payload = json.loads(body)
            if payload.get("model") not in {"gpt-4o", "gpt-5.6-sol"}:
                self.send_error(400, "campaign_model_not_allowed")
                return
            request = urllib.request.Request(
                config["base_url"].rstrip("/") + "/chat/completions",
                body,
                headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
            )
            started = time.monotonic()
            response = b""
            status = 502
            try:
                with urllib.request.urlopen(request, timeout=65) as upstream:
                    response, status = upstream.read(), upstream.status
            except urllib.error.HTTPError as error:
                response, status = error.read(), error.code
            except Exception as error:
                response = json.dumps({"error": {"type": type(error).__name__}}).encode()
            record = dict(
                index=index,
                model=payload.get("model"),
                request_sha256=hashlib.sha256(body).hexdigest(),
                response_sha256=hashlib.sha256(response).hexdigest(),
                response_bytes=len(response),
                status=status,
                elapsed_seconds=time.monotonic() - started,
            )
            with lock:
                with (args.out / "relay.jsonl").open("a") as handle:
                    handle.write(json.dumps(record) + "\n")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    server = ThreadingHTTPServer(("127.0.0.1", args.local_port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def forward(channel):
        peer = socket.create_connection(("127.0.0.1", args.local_port), timeout=10)
        try:
            while True:
                readable, _, _ = select.select([channel, peer], [], [], 1)
                for source in readable:
                    chunk = source.recv(65536)
                    if not chunk:
                        return
                    (peer if source is channel else channel).sendall(chunk)
        finally:
            channel.close()
            peer.close()

    deadline = time.monotonic() + 10 * 3600
    try:
        while time.monotonic() < deadline and not (args.out / "stop").exists():
            try:
                with node_connection("207") as client:
                    transport = client.get_transport()
                    transport.set_keepalive(20)
                    transport.request_port_forward("127.0.0.1", args.remote_port)
                    (args.out / "ready.json").write_text(
                        json.dumps(
                            dict(
                                local_port=args.local_port,
                                remote_port=args.remote_port,
                                pid=os.getpid(),
                            )
                        ),
                        encoding="utf-8",
                    )
                    print("LOCAL_CREDENTIAL_RELAY_READY", flush=True)
                    while (
                        time.monotonic() < deadline
                        and not (args.out / "stop").exists()
                        and transport.is_active()
                    ):
                        channel = transport.accept(1)
                        if channel is not None:
                            threading.Thread(target=forward, args=(channel,), daemon=True).start()
                    if transport.is_active():
                        transport.cancel_port_forward("127.0.0.1", args.remote_port)
            except Exception as error:
                with (args.out / "tunnel_events.jsonl").open("a", encoding="utf-8") as log:
                    log.write(
                        json.dumps(dict(error_type=type(error).__name__, utc_seconds=time.time()))
                        + "\n"
                    )
                print("RELAY_RECONNECT " + type(error).__name__, flush=True)
                for _ in range(15):
                    if (args.out / "stop").exists():
                        break
                    time.sleep(1)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
