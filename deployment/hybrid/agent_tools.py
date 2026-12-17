import time


class AgentVlaDispatcher:
    def __init__(self, call_vla, native_success, clock=time.monotonic):
        self.call_vla, self.native_success, self.clock = call_vla, native_success, clock
        self.receipts = {}

    def handle(self, decision, router):
        if not decision.get("request_vla"):
            return None
        if (
            decision.get("schema") != "rua.hybrid.decision.v1"
            or decision.get("agent_action") != "call_vla"
            or decision.get("owner") != "agent"
        ):
            raise ValueError("Agent cannot dispatch this event")
        request_id = decision["request_id"]
        if request_id in self.receipts:
            return dict(self.receipts[request_id], duplicate=True)
        if router.pending is None or any(
            decision.get(key) != router.pending.get(key)
            for key in ("episode_id", "target_id", "frame_id", "reason", "occlusion_evidence")
        ):
            raise ValueError("Agent handoff payload differs from router event")
        now = self.clock()
        router.agent_started_vla(request_id, now)
        receipt = dict(
            request_id=request_id,
            tool="vla",
            started_s=now,
            status="started",
            reason=decision["reason"],
            occlusion_evidence=decision["occlusion_evidence"],
        )
        self.receipts[request_id] = receipt
        try:
            result = self.call_vla(decision)
            success = self.native_success()
            if not isinstance(success, bool):
                raise ValueError("Native completion accessor returned nonboolean")
            receipt.update(status="completed", result=result, native_success=success)
            router.agent_finished_vla(request_id, success)
        except Exception as exc:
            receipt.update(
                status="failed", error=f"{type(exc).__name__}: {exc}", native_success=False
            )
            router.agent_finished_vla(request_id, False)
        receipt["finished_s"] = self.clock()
        receipt["elapsed_s"] = receipt["finished_s"] - now
        return dict(receipt, duplicate=False)
