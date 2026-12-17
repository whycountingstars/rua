"""Exercise concurrent range ownership against a local deterministic HTTP fixture."""

import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from download_coder import part, recover_transfer


class DownloadTest(unittest.TestCase):
    def test_recovery_does_not_duplicate_already_appended_transfer(self):
        with tempfile.TemporaryDirectory(prefix="rua-coder-recover-") as folder:
            path = Path(folder) / "model.safetensors.part00"
            path.write_bytes(b"ab")
            Path(str(path) + ".headers").write_text("Content-Range: bytes 2-5/8\n")
            Path(str(path) + ".transfer").write_bytes(b"cd")
            recover_transfer(path, 0, 7, 8)
            recover_transfer(path, 0, 7, 8)
            self.assertEqual(path.read_bytes(), b"abcd")

    def test_distinct_ranges_and_resume(self):
        payload = bytes(range(256)) * 257

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                start, end = map(int, self.headers["Range"][6:].split("-"))
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(payload)}")
                self.send_header("Content-Length", str(end - start + 1))
                self.end_headers()
                self.wfile.write(payload[start : end + 1])

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix="rua-coder-range-") as folder:
                paths = [Path(folder) / f"model.safetensors.part{i:02}" for i in range(8)]
                chunk = len(payload) // 8
                paths[2].write_bytes(payload[2 * chunk : 2 * chunk + 101])
                with ThreadPoolExecutor(max_workers=8) as pool:
                    futures = [
                        pool.submit(
                            part,
                            f"http://127.0.0.1:{server.server_port}/file",
                            p,
                            i * chunk,
                            (i + 1) * chunk - 1,
                            len(payload),
                        )
                        for i, p in enumerate(paths)
                    ]
                    for future in futures:
                        future.result()
                self.assertEqual(b"".join(p.read_bytes() for p in paths), payload)
                self.assertEqual(len(list(Path(folder).glob("*.part*.headers"))), 8)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
