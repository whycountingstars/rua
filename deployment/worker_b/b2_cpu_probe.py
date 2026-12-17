import gzip
import hashlib
import json

from b2_gpu import CODER, ROOT, encode
from transformers import AutoProcessor


def main():
    processor = AutoProcessor.from_pretrained(
        CODER, local_files_only=True, min_pixels=65536, max_pixels=589824
    )
    bundle = json.loads(gzip.decompress((ROOT / "worker_b2/visual_bundle.json.gz").read_bytes()))
    job = next(j for j in bundle["jobs"] if j["temperature"] == 0)
    body = job["body"]
    part = body["messages"][0]["content"][1]["image_url"]
    part["url"] = bundle["images"][part["url"]]
    output = []
    for order in ("text_image", "image_text"):
        if order == "image_text":
            body["messages"][0]["content"].reverse()
        encoded = encode(processor, body)
        ids = encoded["input_ids"][0].tolist()
        output.append(
            dict(
                order=order,
                tokens=len(ids),
                image_token_start=ids.index(
                    processor.tokenizer.convert_tokens_to_ids("<|vision_start|>")
                ),
                input_ids_sha256=hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
                pixel_values_sha256=hashlib.sha256(
                    encoded["pixel_values"].numpy().tobytes()
                ).hexdigest(),
                image_grid_thw=encoded["image_grid_thw"].tolist(),
            )
        )
    out = ROOT / "logs/B2_cpu_processor_20261203"
    out.mkdir(exist_ok=False)
    (out / "result.json").write_text(
        json.dumps(
            dict(
                conditions=output,
                identical_pixel_values=output[0]["pixel_values_sha256"]
                == output[1]["pixel_values_sha256"],
                gpu_used=False,
            ),
            indent=2,
        )
    )
    print(json.dumps(output), flush=True)


if __name__ == "__main__":
    main()
