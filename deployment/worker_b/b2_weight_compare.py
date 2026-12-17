import hashlib
import json
from pathlib import Path

from safetensors import safe_open

ROOT = Path("/home/wangxiaoyu/rua")


def files(checkpoint):
    index = json.loads((checkpoint / "model.safetensors.index.json").read_text())["weight_map"]
    return index


def digest_tensor(path, key):
    with safe_open(path, framework="pt", device="cpu") as handle:
        tensor = handle.get_tensor(key).contiguous()
        import torch

        raw = tensor.view(torch.uint8).numpy().tobytes()
        return dict(
            sha256=hashlib.sha256(raw).hexdigest(),
            shape=list(tensor.shape),
            dtype=str(tensor.dtype),
        )


def main():
    coder = ROOT / "checkpoints/coder4b"
    base = ROOT / "checkpoints/B2_qwen35_4b"
    left, right = files(coder), files(base)
    assert set(left) == set(right), "Architecture tensor keys differ"
    selected = sorted(k for k in left if k.startswith("model.visual."))
    selected += [
        k
        for k in sorted(left)
        if k
        in [
            "model.language_model.embed_tokens.weight",
            "model.language_model.layers.0.mlp.down_proj.weight",
            "model.language_model.layers.31.mlp.down_proj.weight",
            "model.language_model.norm.weight",
        ]
    ]
    rows = []
    for index, key in enumerate(selected):
        a = digest_tensor(coder / left[key], key)
        b = digest_tensor(base / right[key], key)
        rows.append(dict(key=key, coder=a, base=b, identical=a == b))
        if index % 40 == 0:
            print("HASHED", index + 1, "of", len(selected), flush=True)
    result = dict(
        schema="rua.worker_b.tensor_comparison.v1",
        complete_model_key_sets_equal=True,
        keys=len(left),
        visual_keys=sum(k.startswith("model.visual.") for k in selected),
        visual_changed=sum(
            not r["identical"] and r["key"].startswith("model.visual.") for r in rows
        ),
        sampled_language_changed=sum(
            not r["identical"] and not r["key"].startswith("model.visual.") for r in rows
        ),
        comparison_scope=(
            "All visual tensors and four prespecified language tensors; "
            "CPU only, no statistical causal claim"
        ),
        rows=rows,
    )
    out = ROOT / "logs/B2_weight_compare_20261203"
    out.mkdir(exist_ok=False)
    (out / "result.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}), flush=True)


if __name__ == "__main__":
    main()
