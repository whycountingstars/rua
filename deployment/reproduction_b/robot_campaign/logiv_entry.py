import argparse
import hashlib
import json
import os
import time
from pathlib import Path

from compile_once_entry import worker
from logiv_bridge import frame_from_evidence, import_official, run_with_api


class RecordedClient:
    def __init__(self, client, directory):
        self.client = client
        self.directory = directory
        self.chat = self
        self.completions = self
        self.index = 0

    def with_options(self, **options):
        if options != {"max_retries": 0}:
            raise ValueError(options)
        return self

    def create(self, **request):
        self.directory.mkdir(parents=True, exist_ok=True)
        prefix = self.directory / f"request_{self.index:04d}"
        self.index += 1
        raw = json.dumps(request, ensure_ascii=False).encode("utf-8")
        prefix.with_suffix(".request.json").write_bytes(raw)
        receipt = dict(
            request_sha256=hashlib.sha256(raw).hexdigest(),
            response_received=False,
            usage=None,
            wait_seconds=None,
        )
        prefix.with_suffix(".receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
        started = time.monotonic()
        try:
            response = self.client.with_options(max_retries=0).chat.completions.create(**request)
            data = response.model_dump(mode="json")
            prefix.with_suffix(".response.json").write_text(
                json.dumps(data, ensure_ascii=False), encoding="utf-8"
            )
            receipt.update(response_received=True, usage=data.get("usage"))
            return response
        except BaseException as error:
            receipt["error_type"] = type(error).__name__
            raise
        finally:
            receipt["wait_seconds"] = time.monotonic() - started
            prefix.with_suffix(".receipt.json").write_text(
                json.dumps(receipt, ensure_ascii=False), encoding="utf-8"
            )


def install(args):
    import_official(args.logiv_source)
    import validate
    from logiv.benchmarks import load_task_bundle
    from logiv.perception import GPT4o
    from logiv.planning import VAL, FastDownward
    from openai import OpenAI

    original = validate.load_skills

    def load(source):
        namespace, atoms = original(source)

        def fallback(api):
            evidence = Path(api._out)
            directory = evidence / "logiv_adapter"
            directory.mkdir(parents=True, exist_ok=False)
            bundle = load_task_bundle("robotwin", "move_can_pot")
            client = OpenAI(
                api_key=os.environ[args.key_env],
                base_url=os.environ.get(args.base_url_env),
                max_retries=0,
                timeout=args.request_timeout,
            )
            perception = GPT4o(
                RecordedClient(client, directory / "model_calls"),
                bundle.predicate_descriptions,
                bundle.object_descriptions,
                model=args.model,
            )
            return run_with_api(
                api,
                namespace,
                args.logiv_source,
                perception,
                lambda task: FastDownward(task, args.downward),
                lambda task: VAL(task, str(args.val.resolve())),
                lambda: frame_from_evidence(evidence, api._n_obs - 1),
                directory,
            )

        namespace["fallback"] = fallback
        return namespace, atoms

    validate.load_skills = load


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--clip-path", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--logiv-source", type=Path, required=True)
    parser.add_argument("--downward", type=Path, required=True)
    parser.add_argument("--val", type=Path, required=True)
    parser.add_argument("--model", default="gpt-4o")
    parser.add_argument("--key-env", default="OPENAI_API_KEY")
    parser.add_argument("--base-url-env", default="OPENAI_BASE_URL")
    parser.add_argument("--request-timeout", type=float, default=60.0)
    args = parser.parse_args()
    for path in (args.downward, args.val):
        if not path.is_file():
            raise ValueError(f"planner_or_validator_missing:{path}")
    if not os.environ.get(args.key_env):
        raise ValueError("configured_api_key_environment_missing")
    campaign = args.work_root.resolve() / "campaign"
    config = json.loads((campaign / "campaign.json").read_bytes())
    if config.get("reproduction_scope") != "matched_adaptation_LOGIV_reconstructed_core":
        raise ValueError("stage_separate_LOGIV_campaign_first_do_not_mix_original_F_results")
    if not (campaign / "candidates/L/skills.py").is_file():
        raise ValueError("matched_candidate_L_missing")
    manifest = config["adapter_manifest"]
    for name, expected in manifest["files"].items():
        actual = hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError("staged_adapter_changed:" + name)
    for name, expected in manifest["official_logiv_files"].items():
        actual = hashlib.sha256((args.logiv_source / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError("staged_official_logiv_changed:" + name)
    args.operation = "episode"
    args.candidate = "L"
    args.episode_hook = lambda: install(args)
    worker(args)


if __name__ == "__main__":
    main()
