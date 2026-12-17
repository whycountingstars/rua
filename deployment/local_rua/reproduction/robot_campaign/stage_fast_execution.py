import hashlib
import json
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    root = Path(__file__).resolve().parents[4]
    source = Path(__file__).parent
    package = root / "runs/B_fast_caller_delivery_20261212_v1/B_fast_caller_20261212_v1.tar.gz"
    expected = "52d70d9ba9f96cf6ca3086c1ebbbfd55a8183cdc07d9e1c62b463e73d8f28dfe"
    if hashlib.sha256(package.read_bytes()).hexdigest() != expected:
        raise ValueError("B_caller_package_changed")
    receipt = []
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            for path in [
                package,
                source / "fast4b_service.py",
                source / "fast_shared_experiment.py",
            ]:
                target = REMOTE_CODE + "/" + path.name
                sftp.put(str(path), target)
                with sftp.open(target, "rb") as handle:
                    actual = hashlib.sha256(handle.read()).hexdigest()
                if actual != hashlib.sha256(path.read_bytes()).hexdigest():
                    raise ValueError("source_upload_changed:" + path.name)
                receipt.append(dict(path=target, sha256=actual))
        script = f"""
import hashlib,json,pathlib,tarfile
r=pathlib.Path({REMOTE_CODE!r})
p=r/'overnight_20261212/fast_caller_delivery'
p.mkdir(exist_ok=False)
with tarfile.open(r/{package.name!r}) as a:
 for m in a:
  t=(p/m.name).resolve()
  if not m.isfile() or not t.is_relative_to(p.resolve()):raise ValueError('invalid_B_package')
  t.parent.mkdir(parents=True,exist_ok=True)
  t.write_bytes(a.extractfile(m).read())
print(json.dumps({{'staged':str(p)}}))
"""
        result = run(client, "python3 -", script)
        receipt.append(result)
        if result["returncode"]:
            raise RuntimeError(result)
    output = root / "runs/A_robot_campaign_20261212_v1/stage_fast_execution.json"
    output.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
