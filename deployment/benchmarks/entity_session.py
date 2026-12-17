import copy
from concurrent.futures import ThreadPoolExecutor

from entity_advisor import InstructionEntityCache


class EntitySession:
    def __init__(self, model_sha256, infer, executor=None):
        self.cache = InstructionEntityCache(model_sha256)
        self.infer = infer
        self.executor = executor or ThreadPoolExecutor(max_workers=1)
        self.owns_executor = executor is None
        self.current = None
        self.pending = None
        self.closed = False
        self.model_calls = 0

    def begin(self, goal_id, instruction, supported):
        if self.closed or not isinstance(goal_id, str) or not goal_id:
            raise ValueError("Open session and goal ID required")
        supported = tuple(sorted(set(supported)))
        key = self.cache.key(instruction, supported)
        if self.current and self.current["goal_id"] == goal_id and self.current["key"] == key:
            return self.poll()
        self.current = dict(
            goal_id=goal_id,
            instruction=instruction,
            supported=supported,
            key=key,
            status="pending",
            advice=None,
        )
        cached = self.cache.lookup(instruction, supported)
        if cached is not None:
            if self.pending:
                self.pending["future"].cancel()
            self.pending = None
            self.current.update(status="ready", advice=cached)
        elif not self.pending or self.pending["key"] != key:
            if self.pending:
                self.pending["future"].cancel()
            self.pending = dict(key=key, future=self.executor.submit(self.infer, instruction))
            self.model_calls += 1
        return self.poll()

    def poll(self):
        if self.closed:
            raise ValueError("Session closed")
        if self.current is None:
            return dict(status="idle", actionable=False)
        if self.pending and self.pending["future"].done():
            pending = self.pending
            self.pending = None
            if pending["key"] == self.current["key"]:
                try:
                    response = pending["future"].result()
                    advice = self.cache.record(
                        self.current["instruction"],
                        self.current["supported"],
                        response["raw"],
                        response["instruction"],
                        response["model_sha256"],
                    )
                    self.current.update(status="ready", advice=advice)
                except Exception as exc:
                    self.current.update(status="error", advice=None, error=type(exc).__name__)
        result = {
            key: copy.deepcopy(value)
            for key, value in self.current.items()
            if key not in ["key", "supported"]
        }
        result.update(
            actionable=False,
            model_calls=self.model_calls,
            requires_current_visual_identity=True,
            completion_state="unknown",
        )
        return result

    def close(self):
        if self.pending:
            self.pending["future"].cancel()
        if self.owns_executor:
            self.executor.shutdown(wait=False, cancel_futures=True)
        self.closed = True
