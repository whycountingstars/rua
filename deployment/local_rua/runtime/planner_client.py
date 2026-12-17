import base64
import io
import json
import os
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).absolute().parents[3]


def parse_json(raw):
    text = raw.strip()
    if text.upper() in {"PASS", "FAIL", "UNKNOWN"}:
        return {"status": text.lower()}
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def normalized_usage(usage):
    if not isinstance(usage, dict):
        return None
    input_details = usage.get("prompt_tokens_details") or usage.get("input_tokens_details") or {}
    output_details = (
        usage.get("completion_tokens_details") or usage.get("output_tokens_details") or {}
    )
    return {
        "input_tokens": usage.get("prompt_tokens", usage.get("input_tokens")),
        "output_tokens": usage.get("completion_tokens", usage.get("output_tokens")),
        "cached_input_tokens": input_details.get("cached_tokens"),
        "reasoning_tokens": output_details.get("reasoning_tokens"),
        "total_tokens": usage.get("total_tokens"),
    }


class PlannerClient:
    def __init__(self, out, ledger, *, model=None, base_url=None, max_calls=20, timeout_s=90):
        cfg = json.loads((ROOT / "deployment/config.json").read_text(encoding="utf-8"))["planner"]
        self.base_url = (base_url or cfg["base_url"]).rstrip("/")
        self.model = model or cfg["model"]
        self.key = (
            None
            if self.base_url.startswith("http://127.0.0.1:")
            else os.environ.get(cfg["api_key_env"])
        )
        if self.key is None and not self.base_url.startswith("http://127.0.0.1:"):
            raise RuntimeError("Configured planner credential unavailable")
        self.out, self.ledger = Path(out), ledger
        self.out.mkdir(parents=True, exist_ok=True)
        self.calls, self.max_calls, self.timeout_s = 0, max_calls, timeout_s

    def ask(self, system, text, images=(), *, component="planner", max_tokens=700):
        if self.calls >= self.max_calls:
            raise RuntimeError("Model request budget exhausted")
        self.calls += 1
        request_id = f"{component}_{self.calls:03d}"
        content = [{"type": "text", "text": text}]
        image_paths = []
        for index, rgb in enumerate(images):
            data = io.BytesIO()
            Image.fromarray(np.asarray(rgb, dtype=np.uint8)).save(data, format="PNG")
            name = f"{request_id}_{index}.png"
            (self.out / name).write_bytes(data.getvalue())
            image_paths.append(name)
            content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": "data:image/png;base64,"
                        + base64.b64encode(data.getvalue()).decode(),
                    },
                }
            )
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "temperature": 0,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        audit = {
            "model": self.model,
            "system": system,
            "text": text,
            "images": image_paths,
            "max_tokens": max_tokens,
            "temperature": 0,
        }
        (self.out / f"{request_id}_request.json").write_text(
            json.dumps(audit, indent=2), encoding="utf-8"
        )
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        request = urllib.request.Request(
            self.base_url + "/chat/completions", json.dumps(body).encode(), headers=headers
        )
        start = time.monotonic()
        response, status, ready_s = None, "failed", None
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as handle:
                raw_response = handle.read()
                ready_s = time.monotonic()
                response = json.loads(raw_response)
            (self.out / f"{request_id}_response.json").write_text(
                json.dumps(response, indent=2), encoding="utf-8"
            )
            raw = response["choices"][0]["message"]["content"]
            result = parse_json(raw)
            status = "ok"
            return result
        except Exception as exc:
            (self.out / f"{request_id}_error.json").write_text(
                json.dumps(
                    {
                        "error_type": type(exc).__name__,
                        "response_saved": response is not None,
                    }
                ),
                encoding="utf-8",
            )
            raise
        finally:
            end = ready_s if ready_s is not None else time.monotonic()
            diagnostics = response.get("diagnostics", {}) if response else {}
            self.ledger.record_call(
                component,
                request_id=request_id,
                model=self.model,
                submitted_s=start,
                finished_s=end,
                blocking_intervals_s=[(start, end)],
                status=status,
                usage=normalized_usage(response.get("usage")) if response else None,
                server_inference_s=diagnostics.get("inference_s"),
            )


PLAN_PROMPT = """Decompose the manipulation instruction into ordered single-subject stages.
Return JSON only: {"stages":[{"id":"s1","subject":"alphabet soup can","destination":"basket",
"skill":"pick_place","instruction":"put the alphabet soup in the basket",
"acceptance":"The specified soup is inside the specified basket and released",
"acceptance_goal":{"target":"alphabet soup can","target_kind":"object",
"part":"","detector_class":"alphabet_soup",
"appearance":"red and green can with alphabet soup label",
"relation":"inside","reference":"basket","reference_appearance":"brown woven basket",
"completion_cue":"target released",
"assertion":"The alphabet soup can is released inside the basket."},
"requires":[]}]}.
Use only task nouns, no simulator identifiers or coordinates. skill may be pick_place, open, close,
turn_on, turn_off, push. Keep spatial/color qualifiers when needed. Every moved object is a stage.
requires contains earlier stage ids. Do not invent actions or objects. Opening a drawer and
placing an item inside are separate stages. Describe observable final conditions.
instruction is the exact natural-language action for the low-level policy. Preserve in/on/under,
spatial qualifiers, target identity, and articulation. Include necessary prerequisite actions.
For every stage, provide acceptance_goal with target and target_kind (object or part).
part is empty for whole objects and names the requested component for parts.
detector_class is the parent whole-object class, not a claim that its part is detected.
Include visible appearance cues and a relation from
inside/on_top_of/left_of/right_of/above/below/open/closed/on/off,
the reference object phrase, and its appearance. For open/closed/on/off, use the fixture or control
as reference. Add a completion_cue and a short positive assertion that states the exact visible end
condition, including release when required. Do not claim settled/stable unless a temporal stability
check is available. The acceptance_goal is the only input for the
visual verifier; keep it short and concrete. This task uses a closed-set local detector: target and
reference must map to one of its known object classes. Do not claim unsupported color, size or label
attributes are visually verified. If the goal requires an unknown class or visual attribute,
retain it in the goal and expect the visual checker to return unknown rather than pass.
"""


VERIFY_PROMPT = """You are an independent visual checker. The acceptance goal is a desired state,
not evidence that the state already happened. Inspect both images as simultaneous views.
PASS only if visible image evidence shows the same target and appearance satisfies the relation,
reference and completion cue. FAIL only if the target is visible and the relation is clearly false.
UNKNOWN if identity or relation cannot be established. Never assume the assertion is true.
Reply with exactly one word: PASS, FAIL or UNKNOWN. No explanation.
"""


def validate_plan(value):
    rows = value.get("stages")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 12:
        raise ValueError("Invalid stage list")
    seen = set()
    allowed = {"pick_place", "open", "close", "turn_on", "turn_off", "push"}
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"instruction"} != {
            "id",
            "subject",
            "destination",
            "skill",
            "acceptance",
            "acceptance_goal",
            "requires",
        }:
            raise ValueError("Unexpected stage fields")
        if any(
            not isinstance(row[k], str) or not row[k].strip()
            for k in ("id", "subject", "skill", "acceptance")
        ):
            raise ValueError("Nonempty stage strings required")
        if row["skill"] not in allowed or row["id"] in seen:
            raise ValueError("Unsupported skill or duplicate stage id")
        if "instruction" in row and (
            not isinstance(row["instruction"], str) or not row["instruction"].strip()
        ):
            raise ValueError("Invalid stage instruction")
        if not isinstance(row["destination"], str):
            raise ValueError("Invalid stage destination")
        goal = row["acceptance_goal"]
        goal_fields = {
            "target",
            "target_kind",
            "part",
            "detector_class",
            "appearance",
            "relation",
            "reference",
            "reference_appearance",
            "completion_cue",
            "assertion",
        }
        if not isinstance(goal, dict) or set(goal) != goal_fields:
            raise ValueError("Acceptance goal must use the visual goal schema")
        if any(
            not isinstance(goal[k], str) or (k != "part" and not goal[k].strip())
            for k in goal_fields
        ):
            raise ValueError("Acceptance goal fields must be nonempty strings")
        if goal["target_kind"] not in {"object", "part"}:
            raise ValueError("target_kind must be object or part")
        if (goal["target_kind"] == "object" and goal["part"] != "") or (
            goal["target_kind"] == "part" and not goal["part"].strip()
        ):
            raise ValueError(
                "Part targets require a part name; whole-object targets require an empty part"
            )
        if goal["target"].strip().casefold() != row["subject"].strip().casefold():
            raise ValueError("Acceptance target must match the stage subject")
        if goal["relation"] not in {
            "inside",
            "on_top_of",
            "left_of",
            "right_of",
            "above",
            "below",
            "open",
            "closed",
            "on",
            "off",
        }:
            raise ValueError("Unsupported visual relation")
        if goal["target"].strip().casefold() != row["subject"].strip().casefold():
            raise ValueError("Acceptance goal must verify the same stage subject")
        if not isinstance(row["requires"], list) or any(r not in seen for r in row["requires"]):
            raise ValueError("Invalid stage dependencies")
        seen.add(row["id"])
    return rows


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(ROOT / "deployment/local_rua/evaluation"))
    from model_wait_ledger import ModelWaitLedger

    out = ROOT / "runs/A_online_plan_20261209_v1"
    out.mkdir(exist_ok=False)
    ledger = ModelWaitLedger(out / "model_wait.jsonl", episode_id=out.name)
    client = PlannerClient(out / "requests", ledger)
    plan = client.ask(
        PLAN_PROMPT, "Put both the alphabet soup and the cream cheese box in the basket."
    )
    validate_plan(plan)
    (out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(json.dumps({"plan": plan, "accounting": ledger.summary()}))
