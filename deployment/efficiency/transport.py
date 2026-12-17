import copy
import hashlib
import json
import time
from pathlib import Path

from accounting import normalize_usage, summarize_attempts


class MeteredTransport:
    def __init__(self, post, path, model, max_requests=8, known_token_budget=24000, transform=None):
        self.post, self.path, self.model = post, Path(path), model
        self.max_requests, self.known_token_budget = max_requests, known_token_budget
        self.attempts = []
        self.transform = transform

    def __call__(self, url, body, timeout_s):
        spent = sum(
            (normalize_usage(r.get("usage")) or {}).get("total_tokens", 0) for r in self.attempts
        )
        if len(self.attempts) >= self.max_requests or spent >= self.known_token_budget:
            return 400, {"error": {"message": "Experiment model-request/token ceiling reached"}}
        if any(normalize_usage(r.get("usage")) is None for r in self.attempts):
            return 400, {"error": {"message": "Unknown usage: stop instead of free retry"}}
        start = time.perf_counter()
        row = dict(
            attempt_id=f"planner-{len(self.attempts) + 1}",
            model=self.model,
            role="planner",
            usage=None,
            input_message_count=len(body["messages"]),
        )
        try:
            request = self.transform(body) if self.transform else body
            row["sent_message_count"] = len(request["messages"])
            audited = copy.deepcopy(request)
            for message in audited["messages"]:
                if isinstance(message.get("content"), list):
                    for part in message["content"]:
                        if part.get("type") == "image_url":
                            url_value = part["image_url"]["url"]
                            part["image_url"] = dict(
                                uri_sha256=hashlib.sha256(url_value.encode()).hexdigest()
                            )
            audit_path = self.path.parent / "requests"
            audit_path.mkdir(exist_ok=True)
            (audit_path / (row["attempt_id"] + ".json")).write_text(
                json.dumps(audited, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            status, payload = self.post(url, request, timeout_s)
            row.update(
                http_status=status,
                usage=payload.get("usage") if isinstance(payload, dict) else None,
            )
            return status, payload
        except Exception as exc:
            row.update(http_status=0, error_type=type(exc).__name__)
            raise
        finally:
            row["latency_s"] = time.perf_counter() - start
            self.attempts.append(row)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row) + "\n")

    def summary(self):
        return summarize_attempts(self.attempts)
