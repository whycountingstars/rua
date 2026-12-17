import argparse
import ast
import hashlib
import json
from pathlib import Path


def literal_assignment(path, name):
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise ValueError(f"Missing literal assignment: {name}")


def audit(sources, pilot):
    manifest = json.loads((sources / "ontology_sources.json").read_text(encoding="utf-8"))
    verified = {}
    for entry in manifest:
        if "error" in entry:
            continue
        data = (sources / entry["file"]).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"Source digest mismatch: {entry['file']}")
        verified[entry["file"]] = entry
    categories = literal_assignment(sources / "paco_categories.py", "PACO_CATEGORIES")
    labels = {row["name"] for row in categories}
    document = json.loads(pilot.read_text(encoding="utf-8"))
    if document.get("schema") != "rua.part_target_pilot.v1":
        raise ValueError("Unsupported pilot schema")
    rows = []
    for case in document["cases"]:
        if "paco_categories.py" not in verified:
            raise ValueError("Missing PACO source manifest")
        partnet_labels = set()
        if case["partnet_file"]:
            if case["partnet_file"] not in verified:
                raise ValueError("Missing PartNet source manifest")
            partnet_labels = {
                line.split()[1]
                for line in (sources / case["partnet_file"])
                .read_text(encoding="utf-8")
                .splitlines()
                if line.strip()
            }
        rows.append(
            {
                **case,
                "paco_exact_label_exists": case["paco_label"] in labels,
                "partnet_exact_label_exists": (
                    case["partnet_label"] in partnet_labels if case["partnet_file"] else None
                ),
                "additional_measurement_required": bool(case["extra_evidence"]),
                "vision_accuracy_measured": False,
                "online_supported": False,
            }
        )
    return {
        "schema": "rua.part_coverage_audit.v1",
        "sources": list(verified.values()),
        "pilot_sha256": hashlib.sha256(pilot.read_bytes()).hexdigest(),
        "paco_object_categories": sum(row["supercategory"] == "OBJECT" for row in categories),
        "paco_object_part_categories": sum(row["supercategory"] != "OBJECT" for row in categories),
        "cases": rows,
        "summary": {
            "requests": len(rows),
            "paco_exact_labels": sum(row["paco_exact_label_exists"] for row in rows),
            "partnet_exact_labels": sum(row["partnet_exact_label_exists"] is True for row in rows),
            "not_a_model_evaluation": True,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.sources, args.pilot)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "coverage.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()
