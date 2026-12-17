import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[2]


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def stats(values):
    return dict(n=len(values),p50=float(np.percentile(values,50)),
                p95=float(np.percentile(values,95)),sum=float(sum(values))) if values else None


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--records',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    original=json.loads((ROOT/'runs/B7_real_rpc_20261204_r1/summary.json').read_text())
    compressed=json.loads((ROOT/'runs/B7_relay_rpc_20261204_r1/summary.json').read_text())
    server=rows(args.records/'requests.jsonl')
    local=rows(ROOT/'runs/B7_relay_local_20261204.jsonl')
    remote=rows(args.records/'relay_requests.jsonl')
    assert len(local)>=3 and len(remote)>=3
    for left,right in zip(local[:3],remote[:3],strict=True):
        assert left['request_sha256']==right['request_sha256']
        assert left['raw_request_bytes']==right['raw_request_bytes']
    assert len(original['requests'])==4 and len(compressed['requests'])==2
    sources=json.loads((ROOT/'runs/B7_chunk_source_20261204_bytes_r2/sources.json').read_text())
    for index,(name,value) in enumerate(sources.items()):
        path=ROOT/'runs/B7_chunk_source_20261204_bytes_r2'/f'{index:02}_{Path(name).name}'
        assert hashlib.sha256(path.read_bytes()).hexdigest()==value['sha256']
    for folder in ['B7_real_rpc_20261204_r1','B7_relay_rpc_20261204_r1']:
        for path in (ROOT/'runs'/folder).glob('actions_*.npy'):
            actions=np.load(path,allow_pickle=False)
            assert actions.shape==(5,7) and np.isfinite(actions).all()
    summary=dict(
        b_requests=6,b_executed_actions=0,b_planner_or_4b_requests=0,
        initial_model_cold_s=server[0]['model_wall_s'],
        initial_model_warm_s=stats([r['model_wall_s'] for r in server[1:4]]),
        initial_rpc_cold_s=original['requests'][0]['rpc_wall_s'],
        initial_rpc_warm_s=stats([r['rpc_wall_s'] for r in original['requests'][1:]]),
        compressed_rpc_s=stats([r['rpc_wall_s'] for r in compressed['requests']]),
        wire_compression_ratio=local[1]['compressed_bytes']/local[1]['raw_request_bytes'],
        raw_request_bytes=local[1]['raw_request_bytes'],
        compressed_request_bytes=local[1]['compressed_bytes'],
        relay_request_hashes_match=True,
        remote_model_requests_at_snapshot=len(server),
        a_requests_at_snapshot=len(server)-6,
        known_model_request_wall_at_snapshot_s=sum(r['model_wall_s'] for r in server),
        limitations=[
            'Nonconcurrent transport probes; changing network and ONNX transfers confound latency',
            'Only first4 requests isolated for cold/warm; later requests may include A episodes',
            'Output varies under eval; lossless transport proven by byte SHA, not action equality',
            'No task-success or endpoint latency gain inferred from local model wall time',
        ],
    )
    args.out.write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
