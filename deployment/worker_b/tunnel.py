import argparse
import socket
import socketserver
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="207", choices=["200", "204", "207"])
    parser.add_argument("--port", type=int, default=18839)
    args = parser.parse_args()
    with node_connection(args.node) as node:
        transport = node.get_transport()
        current = transport
        while current is not None:
            current.set_keepalive(5)
            current = getattr(current.sock, "transport", None)

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                channel = transport.open_channel(
                    "direct-tcpip", ("127.0.0.1", args.port), self.request.getpeername(), timeout=20
                )

                def receive():
                    try:
                        while data := channel.recv(65536):
                            self.request.sendall(data)
                    except (OSError, EOFError):
                        pass
                    finally:
                        try:
                            self.request.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass

                threading.Thread(target=receive, daemon=True).start()
                try:
                    while data := self.request.recv(65536):
                        channel.sendall(data)
                finally:
                    channel.close()

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        with Server(("127.0.0.1", args.port), Handler) as server:
            print(f"B_TUNNEL_READY node={args.node} port={args.port}", flush=True)
            try:
                server.serve_forever(poll_interval=0.5)
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
