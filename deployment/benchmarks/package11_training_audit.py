import argparse
import hashlib
import json
import math
import random
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect(run, data, bundle):
    done, config = read(run / "complete.json"), read(run / "adapter_config.json")
    log, order = rows(run / "training.jsonl"), read(run / "sample_order.json")
    training = rows(data / "train.jsonl")
    plan = read(data / "plan.json")
    if done["status"] != "complete" or done["optimizer_steps"] != 100:
        raise ValueError("Fixed100 training job did not finish")
    if len(training) != 400 or [r["step"] for r in log] != list(range(1, 101)):
        raise ValueError("Training examples or optimizer step sequence differs")
    indices = list(range(400))
    random.Random(20261204).shuffle(indices)
    if [r["sample_id"] for r in order] != [training[i]["sample_id"] for i in indices]:
        raise ValueError("Training sample order differs from frozen one-pass order")
    if any(r["epoch"] != 0 for r in order):
        raise ValueError("Unexpected repeated training epoch")
    if any(len(r["tokens"]) != 4 for r in log):
        raise ValueError("Gradient accumulation differs")
    if any(not math.isfinite(r[k]) for r in log for k in ["loss", "grad_norm", "wall_s"]):
        raise ValueError("Nonfinite training diagnostic")
    tokens = [t for r in log for t in r["tokens"]]
    if any(not 0 < t["supervised"] < t["input"] <= 256 for t in tokens):
        raise ValueError("Training supervision or sequence bound differs")
    expected_prior = plan["prior_adapter_sha256"]
    if (
        config["prior_sha256"] != expected_prior
        or config["plan"]["fixed_training"] != plan["fixed_training"]
    ):
        raise ValueError("Warm-start artifact or fixed training settings differ")
    if len(config["targets"]) != 50 or config["trainable_parameters"] != 3809280:
        raise ValueError("Unexpected trainable architecture")
    if any(
        "language_model.layers." not in n or "visual" in n or not n.endswith(("lora_A", "lora_B"))
        for n in config["trainable_names"]
    ):
        raise ValueError("Nonlanguage or nonadapter trainable parameter")
    receipt = read(run / "input_receipt.json")
    if set(receipt) != {"train.jsonl", "validation.jsonl", "plan.json"}:
        raise ValueError("Unexpected trainer input files")
    for name, sha in receipt.items():
        if digest(bundle / name) != sha:
            raise ValueError("Runtime training receipt differs from staged bundle")
        if name != "plan.json" and digest(data / name) != sha:
            raise ValueError("Trainer data differs from A frozen source")
    return dict(
        optimizer_steps=100,
        microbatches=400,
        unique_training_examples=len({r["sample_id"] for r in order}),
        deterministic_sample_order_verified=True,
        prior_sha256=expected_prior,
        all_loss_gradient_finite=True,
        processed_tokens=sum(t["input"] for t in tokens),
        supervised_tokens=sum(t["supervised"] for t in tokens),
        max_sequence=max(t["input"] for t in tokens),
        train_s=done["train_s"],
        load_s=config["load_s"],
        job_wall_s=done["total_wall_s"],
        peak_allocated_mib=max(r["peak_allocated_mib"] for r in log),
        adapter_sha256=done["adapter_sha256"],
        validation_requests=done["model_requests"],
        first_loss=log[0]["loss"],
        last_loss=log[-1]["loss"],
        mean_first10_loss=sum(r["loss"] for r in log[:10]) / 10,
        mean_last10_loss=sum(r["loss"] for r in log[-10:]) / 10,
        no_full_base_before_after_tensor_hash_audit=True,
        scope="Training/input provenance only; loss is not test quality or robot success",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = inspect(args.run, args.data, args.bundle)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
