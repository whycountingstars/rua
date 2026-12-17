import argparse
import hashlib
import io
import json
import urllib.request
import zipfile
from pathlib import Path


class RangeFile(io.RawIOBase):
    def __init__(self, url, size, out):
        self.url, self.size, self.out = url, size, out
        self.position = 0
        self.requests = []

    def seek(self, offset, whence=0):
        self.position = offset + (0 if whence == 0 else self.position if whence == 1 else self.size)
        return self.position

    def tell(self):
        return self.position

    def seekable(self):
        return True

    def read(self, count=-1):
        count = self.size - self.position if count < 0 else min(count, self.size - self.position)
        if count <= 0:
            return b""
        if count > 8 * 1024 * 1024:
            raise ValueError("metadata_range_over_8MiB")
        start, end = self.position, self.position + count - 1
        request = urllib.request.Request(
            self.url + f"?b_meta_range={start}_{end}",
            headers={"Range": f"bytes={start}-{end}", "User-Agent": "rua-B-metadata"},
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            content_range = response.headers.get("Content-Range", "")
            if response.status != 206 or not content_range.startswith(f"bytes {start}-{end}/"):
                raise ValueError("metadata_range_mismatch:" + content_range)
            data = response.read(count + 1)
        if len(data) != count:
            raise ValueError("metadata_range_size_mismatch")
        path = self.out / f"range_{start}_{end}.bin"
        path.write_bytes(data)
        self.requests.append(dict(start=start, end=end, sha256=hashlib.sha256(data).hexdigest()))
        self.position += len(data)
        return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    revision = "3dc3b798668feb99ac61cc9086d84cbcc3d79186"
    url = (
        "https://huggingface.co/datasets/TianxingChen/RoboTwin2.0/resolve/"
        + revision
        + "/objects.zip"
    )
    remote = RangeFile(url, 3737778549, args.out)
    report = dict(revision=revision, status="pending", archive_whole_sha_verified=False)
    try:
        with zipfile.ZipFile(remote) as archive:
            entries = archive.infolist()
            metadata = {}
            for suffix in ("objaverse/list.json", "same.json"):
                names = [entry.filename for entry in entries if entry.filename.endswith(suffix)]
                if len(names) != 1:
                    raise ValueError("ambiguous_metadata:" + suffix)
                raw = archive.read(names[0])
                (args.out / suffix.replace("/", "_")).write_bytes(raw)
                metadata[suffix] = json.loads(raw)
            listing = [
                dict(
                    name=item.filename,
                    bytes=item.file_size,
                    compressed=item.compress_size,
                    crc32=item.CRC,
                    offset=item.header_offset,
                )
                for item in entries
            ]
            (args.out / "zip_directory.json").write_text(json.dumps(listing), encoding="utf-8")
            report.update(status="metadata_read_crc_checked", entries=len(entries))
            report["objaverse_classes"] = metadata["objaverse/list.json"]["item_names"]
            report["numbered_directories"] = sorted(
                {
                    part
                    for item in entries
                    for part in Path(item.filename).parts
                    if "_" in part and part.split("_", 1)[0].isdigit()
                }
            )
            report["limit"] = "numbered model stable flags not read; directory set is a superset"
    except Exception as error:
        report.update(status="failed_preserved", error_type=type(error).__name__, error=str(error))
    report["ranges"] = remote.requests
    (args.out / "review.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({key: report[key] for key in ("status",)}))


if __name__ == "__main__":
    main()
