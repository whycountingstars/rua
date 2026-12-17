import argparse
import hashlib
import json
from pathlib import Path

import fitz


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--papers", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "text").mkdir()
    (args.out / "pages").mkdir()
    manifest = []
    for index, path in enumerate(sorted(args.papers.rglob("*.pdf"))):
        raw = path.read_bytes()
        with fitz.open(path) as document:
            pages = [page.get_text(sort=True) for page in document]
            stem = f"paper_{index:03d}"
            text_path = args.out / f"text/{stem}.txt"
            text_path.write_text(
                "\n\n".join(f"--- PDF PAGE {i + 1} ---\n{text}" for i, text in enumerate(pages)),
                encoding="utf-8",
            )
            pages_path = args.out / f"pages/{stem}.json"
            pages_path.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
            manifest.append(
                dict(
                    file=str(path.absolute()),
                    sha256=hashlib.sha256(raw).hexdigest(),
                    bytes=len(raw),
                    pages=len(pages),
                    text_file=str(text_path),
                    pages_file=str(pages_path),
                    metadata=document.metadata,
                    first_page=pages[0][:1200] if pages else "",
                )
            )
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.out / "extractor_source.py").write_bytes(Path(__file__).read_bytes())
    targets = ["2610.25114", "2612.01225", "2610.40016", "2610.18650", "2612.06021"]
    selected = [row for row in manifest if any(key in row["file"] for key in targets)]
    (args.out / "priority_five.json").write_text(
        json.dumps(selected, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            dict(
                total_pdfs=len(manifest),
                priority=[
                    {key: row[key] for key in ("file", "pages", "text_file")} for row in selected
                ],
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
