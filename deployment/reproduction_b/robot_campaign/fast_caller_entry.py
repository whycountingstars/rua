import argparse
import base64
import hashlib
import json
import runpy
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from compile_once_entry import CLIP_SHA, sha, worker

MODEL = "Haodong082399/Fast-RUA-4B-SFT"
WEIGHT_SHA = "9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2"


def decision_tool(atoms, max_steps):
    step = dict(
        type="object",
        properties={
            "type": dict(type="string", enum=["call", "observe", "state"]),
            "atom": dict(type="string", enum=atoms),
            "args": dict(type="object"),
        },
        required=["type"],
        additionalProperties=False,
    )
    return dict(
        type="function",
        function=dict(
            name="execute_plan",
            description="Execute the next bounded plan using the released frozen robot skills.",
            parameters=dict(
                type="object",
                properties=dict(
                    note=dict(type="string"),
                    plan=dict(type="array", items=step, maxItems=max_steps),
                    finish_after_plan=dict(type="boolean"),
                    abort=dict(type="boolean"),
                ),
                required=["note", "plan", "finish_after_plan", "abort"],
                additionalProperties=False,
            ),
        ),
    )


def response_payload(response):
    choice = response.choices[0]
    if choice.finish_reason not in ("stop", "tool_calls"):
        return {"adapter_error": "truncated_or_incomplete_response"}
    calls = choice.message.tool_calls or []
    if calls:
        if len(calls) != 1 or calls[0].function.name != "execute_plan":
            return {"adapter_error": "one_execute_plan_call_required"}
        try:
            return json.loads(calls[0].function.arguments)
        except (ValueError, TypeError):
            return {"adapter_error": "unparseable_tool_arguments"}
    try:
        return json.loads(choice.message.content or "")
    except (ValueError, TypeError):
        return {"adapter_error": "no_decision_JSON_or_tool"}


class FastBroker:
    def __init__(self, root, episode_id, limits, client, model=MODEL):
        self.root, self.episode_id, self.limits = Path(root), episode_id, limits
        self.client, self.model = client, model
        self.directory = self.root / "evidence" / episode_id / "fast_caller"
        self.directory.mkdir(parents=True, exist_ok=True)

    def decide(self, context, context_sha, index):
        from common import InfraFailure

        directory = self.root / "evidence" / self.episode_id
        frames = sorted(
            directory.glob("observation_*/rgb.png"),
            key=lambda path: int(path.parent.name.rsplit("_", 1)[1]),
        )
        content = [dict(type="text", text=json.dumps(context, ensure_ascii=False))]
        image_sha = None
        if frames:
            data = frames[-1].read_bytes()
            image_sha = hashlib.sha256(data).hexdigest()
            content.append(
                dict(
                    type="image_url",
                    image_url=dict(url="data:image/png;base64," + base64.b64encode(data).decode()),
                )
            )
        request = dict(
            model=self.model,
            temperature=0,
            max_tokens=1024,
            stream=False,
            messages=[
                dict(
                    role="system",
                    content=(
                        "You control a robot through the released frozen skill library. "
                        "Read the public task, current observations, skill manual "
                        "and actual execution log. "
                        "Use execute_plan exactly once per turn; only listed atoms are allowed. "
                        "Never claim success from stale observations. "
                        "Stop or retry as the manual permits. "
                        "finish_after_plan ends the episode after the plan; "
                        "abort requires an empty plan. "
                        "Do not request simulator truth or hidden layouts."
                    ),
                ),
                dict(role="user", content=content),
            ],
            tools=[decision_tool(context["atoms"], self.limits["plan_steps_max"])],
            tool_choice="auto",
        )
        prefix = self.directory / f"decision_{index:03d}"
        prefix.with_suffix(".request.json").write_text(
            json.dumps(request, ensure_ascii=False), encoding="utf-8"
        )
        receipt = dict(
            context_sha256=context_sha,
            image_sha256=image_sha,
            requested_model=self.model,
            response_received=False,
            usage=None,
        )
        started = time.monotonic()
        try:
            response = self.client.chat.completions.create(**request)
            payload = response.model_dump(mode="json")
            prefix.with_suffix(".response.json").write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
            receipt.update(
                response_received=True,
                reported_model=payload.get("model"),
                usage=payload.get("usage"),
            )
            if payload.get("model") != self.model:
                raise InfraFailure("Fast_caller_response_model_identity_mismatch")
            decision = response_payload(response)
            elapsed = time.monotonic() - started
            usage = payload.get("usage") or {}
            return dict(
                status="ok",
                context_sha256=context_sha,
                raw_response=json.dumps(decision, ensure_ascii=False),
                model=payload["model"],
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                cost_usd=None,
                latency_seconds=elapsed,
                waited_seconds=elapsed,
                replayed=False,
            )
        except Exception as error:
            receipt.update(error_type=type(error).__name__, error=str(error))
            raise InfraFailure("Fast_caller_service_or_adapter:" + type(error).__name__) from error
        finally:
            receipt["elapsed_seconds"] = time.monotonic() - started
            prefix.with_suffix(".receipt.json").write_text(
                json.dumps(receipt, ensure_ascii=False), encoding="utf-8"
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--clip-path", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--request-timeout", type=float, default=90.0)
    args = parser.parse_args()
    config = json.loads((args.work_root / "campaign/campaign.json").read_bytes())
    if config.get("reproduction_scope") != "FastRUA4B_shared_executor_adaptation":
        raise ValueError("requires_separate_staged_Fast_caller_campaign")
    for name, expected in config["caller_source_hashes"].items():
        if sha(Path(__file__).parent / name) != expected:
            raise ValueError("caller_source_changed:" + name)
    if sha(args.checkpoint / "model.safetensors") != WEIGHT_SHA:
        raise ValueError("exact_official_Fast4B_weight_required")
    if sha(args.clip_path) != CLIP_SHA:
        raise ValueError("shared_original_CLIP_weight_required")
    from openai import OpenAI

    client = OpenAI(
        base_url=args.base_url, api_key="local-eval", max_retries=0, timeout=args.request_timeout
    )
    original_run_path = runpy.run_path
    original_provider = None
    episode_module = None

    def install():
        nonlocal original_provider, episode_module
        import episode

        if Path(episode.__file__).resolve() != (args.work_root / "runtime/episode.py").resolve():
            raise ValueError("wrong_official_episode_module_path")
        episode_module = episode
        original_provider = episode.FileBroker
        episode.FileBroker = lambda root, episode_id, limits: FastBroker(
            root, episode_id, limits, client
        )

    def execute_path(path, **kwargs):
        if Path(path).resolve() == (args.work_root / "runtime/episode.py").resolve():
            sys.argv[sys.argv.index("--mode") + 1] = "orchestrated"
            episode_module.main()
            return {}
        return original_run_path(path, **kwargs)

    runpy.run_path = execute_path
    try:
        worker(
            SimpleNamespace(
                work_root=args.work_root,
                clip_path=args.clip_path,
                device_uuid=args.device_uuid,
                seed=args.seed,
                operation="episode",
                candidate="S",
                episode_hook=install,
            )
        )
    finally:
        runpy.run_path = original_run_path
        if episode_module is not None:
            episode_module.FileBroker = original_provider
        client.close()


if __name__ == "__main__":
    main()
