import argparse
import json
from pathlib import Path

import numpy as np


def read(path):
    return [json.loads(s) for s in (path/'predictions.jsonl').read_text().splitlines()]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--original',type=Path,required=True)
    parser.add_argument('--candidate',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    original=read(args.original)
    candidate=read(args.candidate)
    lookup={(r['packet_id'],r['condition']):r for r in original}
    assert len(original)==len(candidate)
    details=[]
    for row in candidate:
        other=lookup[row['packet_id'],row['condition']]
        assert row['body_sha256']==other['body_sha256']
        assert row['instrumented']==other['instrumented']
        details.append(dict(packet_id=row['packet_id'],condition=row['condition'],
                            raw_equal=row['raw']==other['raw'],
                            generated_ids_equal=row['generated_ids']==other['generated_ids'],
                            input_equal=row['usage']['prompt_tokens']==
                            other['usage']['prompt_tokens'],
                            original_s=other['latency_s'],candidate_s=row['latency_s'],
                            ratio=row['latency_s']/other['latency_s']))
    summary={}
    for condition in sorted({r['condition'] for r in details}):
        group=[r for r in details if r['condition']==condition]
        summary[condition]=dict(n=len(group),raw_equal=sum(r['raw_equal'] for r in group),
                                ids_equal=sum(r['generated_ids_equal'] for r in group),
                                total_ratio=sum(r['candidate_s'] for r in group)/
                                sum(r['original_s'] for r in group),
                                paired_ratio_p50=float(np.median([r['ratio'] for r in group])))
    args.out.mkdir(exist_ok=False)
    (args.out/'summary.json').write_text(json.dumps(summary,indent=2))
    (args.out/'details.json').write_text(json.dumps(details,indent=2))
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
