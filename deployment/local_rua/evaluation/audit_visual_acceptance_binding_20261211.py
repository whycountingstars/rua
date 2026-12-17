import argparse
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--a-package", type=Path, required=True)
    parser.add_argument("--binding-source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root, package, out = args.root.resolve(), args.a_package.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    implementation = (
        args.binding_source.resolve()
        if args.binding_source
        else root / "deployment/local_rua/offline/visual_acceptance_binding.py"
    )
    snapshot = out / "binding_source_at_audit.py"
    snapshot.write_bytes(implementation.read_bytes())
    spec = importlib.util.spec_from_file_location("binding_under_audit", snapshot)
    binding = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(binding)
    old = root / "runs/A_visual_acceptance_20261210_v2"
    provenance = {r["sample_id"]: r for r in rows(package / "binding_provenance.jsonl")}
    hashes, real, probes = {}, [], []
    input_keys = {
        "sample_id",
        "case_id",
        "step",
        "simulation_time_s",
        "image",
        "geometry",
        "pixel_sha256",
        "image_sha256",
        "geometry_sha256",
        "eef_world_m",
        "gripper_qpos",
        "camera",
        "group",
        "binding_schema",
        "binding_provenance",
    }
    manifests = sorted(package.glob("*/inputs.jsonl"))
    seed_row = None
    for manifest in manifests:
        source_rows = {r["sample_id"]: r for r in rows(old / manifest.parent.name / "inputs.jsonl")}
        current_rows = rows(manifest)
        assert set(source_rows) == {r["sample_id"] for r in current_rows}
        hashes[str(manifest.relative_to(root))] = digest(manifest.read_bytes())
        for row in current_rows:
            sid = row["sample_id"]
            assert set(row) == input_keys
            original = source_rows[sid]
            assert all(row[k] == v for k, v in original.items())
            assert row["binding_provenance"] == "post_hoc_sealed_historical_input"
            geometry_file = manifest.parent / row["geometry"]
            image_file = manifest.parent / row["image"]
            raw = geometry_file.read_bytes()
            image_raw = image_file.read_bytes()
            assert digest(raw) == row["geometry_sha256"]
            assert digest(image_raw) == row["image_sha256"]
            rgb = np.asarray(Image.open(io.BytesIO(image_raw)).convert("RGB"))
            assert digest(rgb.tobytes()) == row["pixel_sha256"]
            hashes[str(geometry_file.relative_to(root))] = digest(raw)
            hashes[str(image_file.relative_to(root))] = digest(image_raw)
            old_geometry = old / manifest.parent.name / original["geometry"]
            old_raw = old_geometry.read_bytes()
            p = provenance[sid]
            assert p["source_geometry_sha256"] == digest(old_raw)
            assert p["bound_geometry_sha256"] == digest(raw)
            assert p["historical_prediction_time_binding_proven"] is False
            with np.load(io.BytesIO(raw), allow_pickle=False) as bound:
                assert set(bound.files) == {
                    "depth",
                    "intrinsic",
                    "cam2world",
                    "sample_id",
                    "step",
                    "camera",
                    "pixel_sha256",
                }
                for key in ("sample_id", "step", "camera", "pixel_sha256"):
                    assert bound[key].shape == () and bound[key].item() == row[key]
                with np.load(io.BytesIO(old_raw), allow_pickle=False) as source:
                    for key in source.files:
                        np.testing.assert_array_equal(source[key], bound[key])
                rotation = bound["cam2world"][:3, :3]
                assert np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6)
                assert np.isclose(np.linalg.det(rotation), 1, atol=1e-6)
                assert bound["intrinsic"][0, 0] > 0 and bound["intrinsic"][1, 1] > 0
                if seed_row is None:
                    seed_row = row
                    seed_image = image_raw
                    seed_arrays = {k: bound[k].copy() for k in bound.files}
            result = binding.inspect_frame(
                manifest.parent,
                row,
                expected_sample_id=sid,
                expected_step=row["step"],
                expected_camera=row["camera"],
            )
            assert result["status"] == "valid"
            np.testing.assert_array_equal(result["rgb"], rgb)
            real.append(dict(sample_id=sid, status="valid"))
    assert len(real) == len(provenance) == 174
    fixture = out / "fixtures"
    fixture.mkdir()
    seed = copy.deepcopy(seed_row)
    seed["image"], seed["geometry"] = "frame.png", "frame.npz"
    (fixture / seed["image"]).write_bytes(seed_image)

    def probe(
        name,
        *,
        row_update=None,
        drop=None,
        array_update=None,
        array_drop=None,
        raw_geometry=None,
        expected=None,
        should_reject=True,
    ):
        row, arrays = copy.deepcopy(seed), {k: v.copy() for k, v in seed_arrays.items()}
        if array_update:
            arrays.update(array_update)
        if array_drop:
            arrays.pop(array_drop)
        path = fixture / row["geometry"]
        np.savez_compressed(path, **arrays)
        row["geometry_sha256"] = digest(path.read_bytes())
        if raw_geometry is not None:
            path.write_bytes(raw_geometry)
            row["geometry_sha256"] = digest(raw_geometry)
        if row_update:
            row.update(row_update)
        if drop:
            row.pop(drop)
        try:
            result = binding.inspect_frame(fixture, row, **(expected or {}))
            safe = {k: v for k, v in result.items() if k not in {"rgb", "geometry"}}
            outcome = result["status"]
        except Exception as error:
            outcome = "uncaught_exception"
            safe = dict(error_type=type(error).__name__, error=str(error))
        passed = outcome == "unknown" if should_reject else outcome == "valid"
        if outcome == "unknown":
            passed = passed and safe.get("retained_in_denominator") is True
        probes.append(
            dict(
                name=name,
                expected="unknown_retained" if should_reject else "valid",
                actual=outcome,
                meets_expectation=passed,
                result=safe,
            )
        )
        if not passed:
            (fixture / f"{name}.npz").write_bytes(path.read_bytes())
            save(fixture / f"{name}.row.json", {**row, "geometry": f"{name}.npz"})

    probe("unchanged", should_reject=False)
    probe("wrong_geometry_hash", row_update={"geometry_sha256": "0" * 64})
    probe("wrong_rgb_hash", row_update={"pixel_sha256": "0" * 64})
    probe("truth_field", row_update={"native_success": True})
    probe("missing_geometry_digest", drop="geometry_sha256")
    probe("missing_schema", drop="binding_schema")
    for key, value in (("sample_id", "other"), ("step", 999), ("camera", "wrist")):
        probe("wrong_request_" + key, expected={"expected_" + key: value})
        probe("wrong_internal_" + key, array_update={key: np.array(value)})
    probe("wrong_internal_pixel", array_update={"pixel_sha256": np.array("0" * 64)})
    probe("missing_internal_camera", array_drop="camera")
    probe("nonscalar_identity", array_update={"step": np.array([0])})
    probe("extra_teacher_array", array_update={"object_position": np.zeros(3)})
    probe("depth_shape", array_update={"depth": np.ones((3, 4))})
    probe("depth_nan", array_update={"depth": np.full((640, 640), np.nan)})
    probe("depth_zero", array_update={"depth": np.zeros((640, 640))})
    probe("intrinsic_singular", array_update={"intrinsic": np.zeros((3, 3))})
    probe("transform_last_row", array_update={"cam2world": np.zeros((4, 4))})
    probe("corrupt_zip", raw_geometry=b"PK\x03\x04broken")
    for name, value in (("collapsed_rotation", 0), ("scaled_rotation", 2)):
        matrix = seed_arrays["cam2world"].copy()
        matrix[:3, :3] *= value
        probe(name, array_update={"cam2world": matrix})
    intrinsic = seed_arrays["intrinsic"].copy()
    intrinsic[0, 0] *= -1
    probe("negative_focal_length", array_update={"intrinsic": intrinsic})
    reflection = seed_arrays["cam2world"].copy()
    reflection[:3, 0] *= -1
    probe("reflected_rotation", array_update={"cam2world": reflection})
    intrinsic = seed_arrays["intrinsic"].copy()
    intrinsic[2, 0] = 0.1
    probe("projective_intrinsic_lastrow", array_update={"intrinsic": intrinsic})
    intrinsic = seed_arrays["intrinsic"].copy()
    intrinsic[1, 0] = 0.1
    probe("lower_intrinsic_element", array_update={"intrinsic": intrinsic})
    probe("missing_intrinsic", array_drop="intrinsic")
    accepted_expected_valid = sum(
        p["actual"] == "valid" and p["expected"] == "valid" for p in probes
    )
    rejected = sum(p["actual"] == "unknown" for p in probes)
    unexpected = [p for p in probes if not p["meets_expectation"]]
    result = dict(
        audited_binding_sha256=digest(snapshot.read_bytes()),
        real_frames_validated=len(real),
        probe_count=len(probes),
        accepted_expected_valid=accepted_expected_valid,
        unknown_retained=rejected,
        unexpected=unexpected,
        probes=probes,
        all_original_geometry_arrays_equal=True,
        post_hoc_provenance_verified=True,
        model_calls=0,
        simulation_calls=0,
        gpu_calls=0,
        limitations=[
            "Mutation probes exercise a copied A binding module on B-owned fixtures.",
            "Freshly recomputed bad-input digests test data validation, not hostile tampering.",
        ],
    )
    save(out / "review.json", result)
    save(out / "real_frames.json", real)
    save(out / "hashes.json", hashes)
    print(json.dumps({k: v for k, v in result.items() if k != "probes"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
