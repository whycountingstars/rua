import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

os.environ["MPLBACKEND"] = "Agg"
os.environ["YOLO_AUTOINSTALL"] = "false"
import torch
from reliability_run import evaluate, predict, write
from ultralytics import YOLO, settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    plan = json.loads((args.data / "plan.json").read_text())
    rows = [json.loads(line) for line in (args.data / "manifest.jsonl").read_text().splitlines()]
    assert hashlib.sha256(args.weights.read_bytes()).hexdigest() == plan["model_checkpoint_sha256"]
    settings.update({"sync": False, "wandb": False, "mlflow": False, "tensorboard": False})
    import yaml

    (args.data / "remote_dataset.yaml").write_text(
        yaml.safe_dump(
            dict(
                path=str(args.data),
                train="images/train",
                val="images/validation",
                names=plan["classes"],
            )
        )
    )
    model = YOLO(str(args.weights))
    validation_rows = [r for r in rows if r["split"] == "validation"]
    primary = {r["frame_id"]: r["primary_target"] for r in validation_rows}
    best = None
    candidate_log = []
    checkpoint = args.out / "selected.pt"

    def check_validation(trainer):
        nonlocal best
        epoch = int(trainer.epoch) + 1
        if epoch % 4 and epoch != plan["epochs"]:
            return
        source = Path(trainer.last)
        candidate = args.out / f"candidate_epoch{epoch}.pt"
        shutil.copyfile(source, candidate)
        detector = YOLO(str(candidate))
        pred = predict(
            detector,
            args.data,
            validation_rows,
            plan["classes"],
            args.out,
            f"validation_epoch{epoch}",
        )
        for threshold in plan["confidence_grid"]:
            summary, details, _ = evaluate(args.data, pred, threshold)
            selected = [d for d in details if d["target"] == primary[d["frame_id"]]]
            hit_rate = sum(d["hit"] for d in selected) / len(selected)
            key = (
                min(hit_rate, summary["hit_rate"]),
                hit_rate + summary["hit_rate"],
                -summary["absent_frames_with_false_positive"],
                threshold,
            )
            result = dict(
                epoch=epoch,
                threshold=threshold,
                summary=summary,
                primary_visible=len(selected),
                primary_hits=sum(d["hit"] for d in selected),
                primary_hit_rate=hit_rate,
                selection_key=key,
            )
            candidate_log.append(result)
            if best is None or key > tuple(best["selection_key"]):
                best = result
                shutil.copyfile(candidate, checkpoint)
                write(
                    args.out / "validation_selection.json",
                    dict(
                        **best,
                        checkpoint_sha256=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
                        test_not_yet_evaluated=True,
                    ),
                )
        write(args.out / "validation_candidates.json", candidate_log)
        del detector
        torch.cuda.empty_cache()
        candidate.unlink()

    model.add_callback("on_fit_epoch_end", check_validation)
    model.train(
        data=str(args.data / "remote_dataset.yaml"),
        epochs=plan["epochs"],
        patience=plan["epochs"] + 1,
        imgsz=640,
        batch=16,
        optimizer="AdamW",
        lr0=0.0003,
        lrf=0.05,
        device=0,
        workers=4,
        seed=20261204,
        deterministic=True,
        amp=False,
        project=str(args.out),
        name="training",
        exist_ok=False,
        plots=False,
        save=True,
        save_period=-1,
        mosaic=0.2,
        close_mosaic=4,
        mixup=0,
        fliplr=0.5,
        degrees=5,
        translate=0.08,
        scale=0.25,
        hsv_h=0.005,
        hsv_s=0.15,
        hsv_v=0.2,
        verbose=False,
    )
    assert best is not None
    detector = YOLO(str(checkpoint))
    test_rows = [r for r in rows if r["split"] == "test"]
    pred = predict(detector, args.data, test_rows, plan["classes"], args.out, "test")
    summary, details, negative = evaluate(args.data, pred, best["threshold"])
    test_primary = {r["frame_id"]: r["primary_target"] for r in test_rows}
    states = {r["frame_id"]: r.get("temporal_truth", {}).get("state") for r in test_rows}
    for detail in details:
        detail["is_manipulated_target"] = detail["target"] == test_primary[detail["frame_id"]]
        detail["temporal_truth_state"] = states[detail["frame_id"]]
    primary_details = [d for d in details if d["is_manipulated_target"]]
    primary_result = dict(
        visible=len(primary_details),
        hits=sum(d["hit"] for d in primary_details),
        refused=sum(d["refused"] for d in primary_details),
    )
    primary_result["hit_rate"] = primary_result["hits"] / primary_result["visible"]
    write(args.out / "test_details.json", details)
    write(args.out / "test_absent.json", negative)
    write(args.out / "test_summary.json", summary)
    shutil.copyfile(args.out / "training/results.csv", args.out / "training_results.csv")
    write(
        args.out / "result.json",
        dict(
            test=summary,
            primary_target_test=primary_result,
            validation=best,
            threshold=best["threshold"],
            point_threshold_pass=summary["hit_rate"] > 0.9 and primary_result["hit_rate"] > 0.9,
            checkpoint_sha256=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
            deployment_ready=False,
            scope=(
                "New task9 full dynamic trajectory; selection on separate task8 only; "
                "no model-controlled action"
            ),
        ),
    )


if __name__ == "__main__":
    main()
