import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import torch
from cached_roles import CachedRoleAssigner


class FixtureModel(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.offset = torch.nn.Parameter(torch.tensor([0.0, 0.1, 0.2]))
        self.text_calls = self.image_calls = 0

    def encode_image(self, images):
        self.image_calls += 1
        return images + self.offset

    def encode_text(self, tokens):
        self.text_calls += 1
        return tokens.float() / 100 + self.offset


def tokenize(prompts):
    return torch.tensor(
        [[len(value), sum(value.encode()) % 53, sum(value.encode()) % 37] for value in prompts],
        dtype=torch.long,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    path = args.source / "runtime/perception_frozen.py"
    saved = {name: sys.modules.get(name) for name in ["clip", "common"]}
    clip = ModuleType("clip")
    clip.tokenize = tokenize
    sys.modules["clip"] = clip
    sys.modules["common"] = SimpleNamespace(CLIP_PATH="fixture_no_checkpoint_loaded")
    results = []

    def record(name, passed):
        results.append(dict(name=name, passed=bool(passed)))

    try:
        spec = importlib.util.spec_from_file_location("B_actual_original_pf", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        model = FixtureModel().eval()
        module.clip_model = lambda: (
            model,
            lambda crop: torch.tensor(crop, dtype=torch.float),
            "cpu",
        )
        expected_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        cached = CachedRoleAssigner(module, expected_sha, max_entries=2)
        crops = [[0.1, 1.0, 0.3], [0.7, 0.2, 0.4]]
        labels = dict(bowl="bowl", target="target bowl")
        original_model_loader = module.clip_model
        expected = module.assign_roles(crops, labels)
        calls = model.text_calls
        first = cached(crops, labels)
        second = cached(crops, dict(reversed(list(labels.items()))))
        record("original_scores_and_assignments_exact", first == expected and second == expected)
        record(
            "reordered_mapping_reuses_sorted_prompt_key",
            model.text_calls == calls + 1 and cached.stats["hits"] == 1,
        )
        record("loader_restored_after_call", module.clip_model is original_model_loader)
        old_image_calls = model.image_calls
        changed_crop = [[0.9, 0.5, 0.1], [0.3, 0.6, 0.2]]
        expected = module.assign_roles(changed_crop, labels)
        actual = cached(changed_crop, labels)
        record(
            "image_features_always_recomputed",
            actual == expected and model.image_calls == old_image_calls + 2,
        )
        changed_labels = dict(bowl="red bowl", target="target bowl")
        calls = model.text_calls
        expected = module.assign_roles(crops, changed_labels)
        actual = cached(crops, changed_labels)
        record(
            "changed_prompt_misses_and_matches",
            actual == expected and model.text_calls == calls + 2,
        )
        with torch.no_grad():
            model.offset.add_(0.3)
        calls = model.text_calls
        expected = module.assign_roles(crops, labels)
        actual = cached(crops, labels)
        record("weight_version_change_misses", actual == expected and model.text_calls == calls + 2)
        record("bounded_cache_evicts", len(cached.cache) == 2 and cached.stats["evictions"] >= 1)
        model.train()
        calls = model.text_calls
        cached(crops, labels)
        cached(crops, labels)
        record(
            "training_mode_bypasses",
            model.text_calls == calls + 2 and cached.stats["bypasses"] == 2,
        )
        model.eval()
        calls = model.text_calls
        errors = []
        for assigner in (module.assign_roles, cached):
            try:
                with torch.autocast("cpu", dtype=torch.bfloat16):
                    assigner(crops, labels)
                errors.append(None)
            except TypeError as error:
                errors.append((type(error).__name__, str(error)))
        record(
            "autocast_context_bypasses",
            model.text_calls == calls + 2
            and cached.stats["bypasses"] == 3
            and errors[0] == errors[1],
        )
        before = module.clip_model
        try:
            cached([], labels)
        except RuntimeError:
            pass
        record(
            "loader_restored_after_original_error",
            module.clip_model is before and not cached.active,
        )
        try:
            CachedRoleAssigner(module, "0" * 64)
            rejected = False
        except ValueError:
            rejected = True
        record("wrong_upstream_source_rejected", rejected)
        report = dict(
            scope="CPU_actual_original_assignment_with_synthetic_encoder_no_CLIP_model_no_GPU",
            source_sha256=expected_sha,
            checks=results,
            stats=cached.stats,
            passed=sum(row["passed"] for row in results),
            total=len(results),
            real_image_and_GPU_equivalence="not_run",
            speedup="not_measured",
        )
        (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report))
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


if __name__ == "__main__":
    main()
