import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/training"))
from reliability_remote import BASE, node_connection  # noqa: E402
from reliability_stage import keepalive  # noqa: E402


def main():
    out = ROOT / "runs/A_hybrid_20261204_onnx"
    manifest = json.loads((out / "artifact.json").read_text())["manifest"]
    partial = out / "locator_stream.partial"
    started = time.monotonic()
    with node_connection("204") as node:
        keepalive(node)
        offset = partial.stat().st_size if partial.exists() else 0
        command = "tail -c +" + str(offset + 1) + " " + BASE + "/hybrid7_export/locator.onnx"
        _, stdout, _ = node.exec_command(command, timeout=600)
        channel = stdout.channel
        count = offset
        with partial.open("ab") as handle:
            while time.monotonic() - started < 600 and count < manifest["bytes"]:
                chunk = stdout.read(min(262144, manifest["bytes"] - count))
                if not chunk:
                    break
                handle.write(chunk)
                count += len(chunk)
                if count // 5_000_000 != (count - len(chunk)) // 5_000_000:
                    print("STREAM_BYTES", count, flush=True)
        if not channel.exit_status_ready():
            channel.close()
            raise TimeoutError("ONNX stream deadline")
        if channel.recv_exit_status() != 0:
            raise RuntimeError("Remote artifact stream failed")
    digest = hashlib.sha256(partial.read_bytes()).hexdigest()
    if count != manifest["bytes"] or digest != manifest["sha256"]:
        raise ValueError("Whole streamed ONNX mismatch")
    partial.replace(out / "locator.onnx")
    report = dict(bytes=count, sha256=digest, elapsed_s=time.monotonic() - started, complete=True)
    (out / "stream_fetch.json").write_text(json.dumps(report, indent=2))
    print("STREAM_SHA_VERIFIED", json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
