"""Read-only probes. Never print credentials or signed download URLs."""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path


def main():
    results = {}
    for name, url in {
        "sam3_weights": "https://huggingface.co/facebook/sam3/resolve/main/sam3.pt",
        "pi05_metadata": "https://huggingface.co/api/models/RLinf/RLinf-Pi05-LIBERO-130-fullshot-SFT",
    }.items():
        try:
            request = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(request, timeout=20) as response:
                results[name] = {"http_status": response.status}
        except urllib.error.HTTPError as exc:
            results[name] = {"http_status": exc.code}
        except Exception as exc:
            results[name] = {"error_type": type(exc).__name__}
    key = os.environ.get("OPENAI_API_KEY")
    if key:
        try:
            request = urllib.request.Request(
                "https://api.openlux.ai/v1/models",
                headers={"Authorization": f"Bearer {key}"},
            )
            with urllib.request.urlopen(request, timeout=20) as response:
                body = json.load(response)
            results["planner_models"] = [
                item["id"]
                for item in body.get("data", [])
                if "gpt-5.6" in str(item.get("id", "")).lower()
            ]
        except urllib.error.HTTPError as exc:
            results["planner_models"] = {"http_status": exc.code}
        except Exception as exc:
            results["planner_models"] = {"error_type": type(exc).__name__}
    else:
        results["planner_models"] = {"api_key_available": False}
    output = Path(__file__).parent / "records" / "service_probe.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
