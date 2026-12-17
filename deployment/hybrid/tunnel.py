import argparse
import select
import socketserver
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="204")
    parser.add_argument("--port", type=int, default=18847)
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
                    "direct-tcpip", ("127.0.0.1", args.port), self.request.getpeername(), timeout=15
                )
                try:
                    while True:
                        readers, _, _ = select.select([channel, self.request], [], [], 1)
                        if channel in readers:
                            data = channel.recv(65536)
                            if not data:
                                break
                            self.request.sendall(data)
                        if self.request in readers:
                            data = self.request.recv(65536)
                            if not data:
                                break
                            channel.sendall(data)
                finally:
                    channel.close()

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        with Server(("127.0.0.1", args.port), Handler) as server:
            print("A_TUNNEL_READY", args.node, args.port, flush=True)
            server.serve_forever(poll_interval=0.5)


if __name__ == "__main__":
    main()
