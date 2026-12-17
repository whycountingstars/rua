import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def main():
    folder = ROOT / "deployment/records/B_fastcollect_20261203"
    service = [
        json.loads(x)
        for x in (folder / "B_20261203_r3/coder_requests.jsonl").read_text().splitlines()
    ]
    perf = [
        json.loads(p.read_text())
        for p in sorted((folder / "B_performance_20261203").glob("request_*.json"))
    ]
    ok = [r for r in perf if r.get("http_status") == 200]
    timing = [r["latency_s"] for r in ok]
    result = dict(
        source="B independently collected node-local server request ledger",
        successful_server_requests=len(service),
        usage={
            k: sum(r["usage"][k] for r in service)
            for k in ["prompt_tokens", "completion_tokens", "total_tokens"]
        },
        server_inference_sum_s=sum(r["diagnostics"]["inference_s"] for r in service),
        peak_allocated_mib=max(r["diagnostics"]["peak_allocated_mib"][0] for r in service),
        performance=dict(
            attempts=len(perf),
            http_200=len(ok),
            guards=len(perf) - len(ok),
            latency_s=dict(
                p50=float(np.percentile(timing, 50)), p95=float(np.percentile(timing, 95))
            ),
            rows=[
                {k: r.get(k) for k in ["name", "latency_s", "usage", "http_status", "error"]}
                for r in perf
            ],
        ),
        limitations=[
            "Successful server ledger does not count a network request never received by server",
            "No billing rates or end-to-end planner comparison, so no cost savings claim",
            "inference_s is synchronized model wall time, not GPU kernel active time",
            "Performance probes output only 2 tokens; budgets 64/192 do not test long generation",
            "Nonstreaming API: TTFT unavailable",
            "No SGLang or same-hardware Turing comparison",
        ],
    )
    out = ROOT / "runs/B_plan_20261203/accounting.json"
    with out.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
