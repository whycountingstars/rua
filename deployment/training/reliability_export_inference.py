import argparse
import hashlib
import json
from pathlib import Path

import torch
from ultralytics import YOLO


def tensor_digest(model):
    digest = hashlib.sha256()
    for name, value in sorted(model.state_dict().items()):
        tensor = value.detach().cpu().contiguous()
        digest.update(name.encode())
        digest.update(str(tensor.dtype).encode())
        digest.update(str(tuple(tensor.shape)).encode())
        digest.update(tensor.reshape(-1).view(torch.uint8).numpy().tobytes())
        if tensor.is_floating_point() and not torch.isfinite(tensor).all():
            raise ValueError("Nonfinite model weights")
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", type=Path, required=True)
    args = parser.parse_args()
    root = args.result
    result = json.loads((root / "result.json").read_text())
    source = root / "selected.pt"
    expected = result["checkpoint_sha256"]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == expected
    checkpoint = torch.load(source, map_location="cpu", weights_only=False)
    model = checkpoint["ema"] if checkpoint.get("ema") is not None else checkpoint["model"]
    before = tensor_digest(model.float())
    artifact = root / "inference.pt"
    assert not artifact.exists()
    torch.save(
        dict(
            model=model,
            train_args=checkpoint.get("train_args", {}),
            version=checkpoint.get("version"),
            date=checkpoint.get("date"),
            license=checkpoint.get("license"),
            source_checkpoint_sha256=expected,
        ),
        artifact,
    )
    loaded = YOLO(str(artifact)).model
    after = tensor_digest(loaded)
    assert before == after, "Inference export changed weights"
    manifest = dict(
        source_checkpoint_sha256=expected,
        inference_sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),
        size_bytes=artifact.stat().st_size,
        tensor_digest=before,
        tensors_exactly_equal=True,
        parameter_count=sum(p.numel() for p in loaded.parameters()),
        classes=loaded.names,
        optimizer_removed=True,
    )
    (root / "inference_manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest), flush=True)


if __name__ == "__main__":
    main()
