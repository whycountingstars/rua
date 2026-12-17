import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

INPUT_FIELDS = {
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


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def seal_frame(source, row, out):
    source, out = Path(source), Path(out)
    require(set(row) <= INPUT_FIELDS, "unexpected_input_fields")
    image_bytes = (source / row["image"]).read_bytes()
    rgb = np.asarray(Image.open(io.BytesIO(image_bytes)).convert("RGB"))
    require(sha256(image_bytes) == row["image_sha256"], "source_image_digest_mismatch")
    require(sha256(rgb.tobytes()) == row["pixel_sha256"], "source_pixel_digest_mismatch")
    geometry_bytes = (source / row["geometry"]).read_bytes()
    with np.load(io.BytesIO(geometry_bytes), allow_pickle=False) as original:
        require(
            set(original.files) == {"depth", "intrinsic", "cam2world"}, "source_geometry_fields"
        )
        arrays = {key: original[key] for key in original.files}
    stem = f"f{row['step']:05d}"
    (out / "inputs").mkdir(parents=True, exist_ok=True)
    geometry_path = out / f"inputs/{stem}.npz"
    np.savez_compressed(
        geometry_path,
        **arrays,
        sample_id=np.array(row["sample_id"]),
        step=np.array(row["step"], dtype=np.int64),
        camera=np.array(row["camera"]),
        pixel_sha256=np.array(row["pixel_sha256"]),
    )
    (out / f"inputs/{stem}.png").write_bytes(image_bytes)
    bound = {
        **row,
        "image": f"inputs/{stem}.png",
        "geometry": f"inputs/{stem}.npz",
        "geometry_sha256": sha256(geometry_path.read_bytes()),
        "binding_schema": "rua.visual.bound_frame.v1",
        "binding_provenance": "post_hoc_sealed_historical_input",
    }
    provenance = dict(
        sample_id=row["sample_id"],
        source_geometry_file=str(source / row["geometry"]),
        source_geometry_sha256=sha256(geometry_bytes),
        bound_geometry_sha256=bound["geometry_sha256"],
        historical_prediction_time_binding_proven=False,
    )
    load_frame(out, bound)
    return bound, provenance


def load_frame(base, row, *, expected_sample_id=None, expected_step=None, expected_camera=None):
    require(set(row) <= INPUT_FIELDS, "unexpected_input_fields")
    require(row.get("binding_schema") == "rua.visual.bound_frame.v1", "binding_schema_required")
    for field, expected in (
        ("sample_id", expected_sample_id),
        ("step", expected_step),
        ("camera", expected_camera),
    ):
        if expected is not None:
            require(row[field] == expected, f"request_{field}_mismatch")
    base = Path(base)
    image_bytes = (base / row["image"]).read_bytes()
    require(sha256(image_bytes) == row["image_sha256"], "image_digest_mismatch")
    rgb = np.asarray(Image.open(io.BytesIO(image_bytes)).convert("RGB"))
    require(sha256(rgb.tobytes()) == row["pixel_sha256"], "pixel_digest_mismatch")
    geometry_bytes = (base / row["geometry"]).read_bytes()
    require(sha256(geometry_bytes) == row["geometry_sha256"], "geometry_digest_mismatch")
    with np.load(io.BytesIO(geometry_bytes), allow_pickle=False) as geometry:
        require(
            set(geometry.files)
            == {"depth", "intrinsic", "cam2world", "sample_id", "step", "camera", "pixel_sha256"},
            "geometry_fields_mismatch",
        )
        for field in ("sample_id", "step", "camera", "pixel_sha256"):
            require(geometry[field].shape == (), f"geometry_{field}_not_scalar")
            require(geometry[field].item() == row[field], f"geometry_{field}_mismatch")
        arrays = {key: geometry[key].copy() for key in ("depth", "intrinsic", "cam2world")}
    require(arrays["depth"].shape == rgb.shape[:2], "depth_image_shape_mismatch")
    require(arrays["intrinsic"].shape == (3, 3), "intrinsic_shape_mismatch")
    require(arrays["cam2world"].shape == (4, 4), "cam2world_shape_mismatch")
    require(all(np.isfinite(value).all() for value in arrays.values()), "nonfinite_geometry")
    require(np.all(arrays["depth"] > 0), "nonpositive_depth")
    require(abs(np.linalg.det(arrays["intrinsic"])) > 1e-12, "singular_intrinsic")
    intrinsic = arrays["intrinsic"]
    require(intrinsic[0, 0] > 0 and intrinsic[1, 1] > 0, "nonpositive_focal_length")
    require(np.allclose(intrinsic[2], [0, 0, 1], atol=1e-8, rtol=0), "invalid_intrinsic_last_row")
    require(abs(intrinsic[1, 0]) <= 1e-8, "invalid_intrinsic_lower_triangle")
    require(np.allclose(arrays["cam2world"][3], [0, 0, 0, 1]), "invalid_homogeneous_transform")
    rotation = arrays["cam2world"][:3, :3]
    require(
        np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6, rtol=0), "nonrigid_camera_rotation"
    )
    require(abs(float(np.linalg.det(rotation)) - 1) <= 1e-6, "improper_camera_rotation")
    return rgb, arrays


def save_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def inspect_frame(base, row, **expected):
    try:
        rgb, geometry = load_frame(base, row, **expected)
    except (ValueError, KeyError, OSError, EOFError, zipfile.BadZipFile) as error:
        return dict(
            status="unknown",
            reason="frame_binding_rejected",
            error_type=type(error).__name__,
            error=str(error),
            sample_id=row.get("sample_id"),
            retained_in_denominator=True,
        )
    return dict(status="valid", rgb=rgb, geometry=geometry)
