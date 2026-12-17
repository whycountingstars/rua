import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path('/home/wangxiaoyu/rua')


def write(path, data):
    path.write_text(json.dumps(data, indent=2, default=str))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--pci', required=True)
    parser.add_argument('--port', type=int, default=18927)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    sys.path.insert(0, str(Path(__file__).parent))
    import torch
    from b4_cuda import pci_bus_id

    assert torch.cuda.is_available() and torch.cuda.device_count() == 1
    actual = pci_bus_id()
    assert actual.split(':')[1].lower() == args.pci.lower()
    write(args.out/'binding.json', dict(
        pid=os.getpid(), pci=actual, visible_devices=os.environ.get('CUDA_VISIBLE_DEVICES'),
        device=str(torch.cuda.get_device_properties(0)),
    ))
    marker = json.loads((ROOT/'logs/download_complete.json').read_text())
    checkpoint = ROOT/'checkpoints/pi05_libero_130'
    checks = []
    for item in marker['files']:
        path = checkpoint/item['name']
        assert path.stat().st_size == item['size'], item['name']
        if item.get('sha256'):
            sha = hashlib.sha256()
            offset = 0
            while offset < item['size']:
                for attempt in range(3):
                    try:
                        with path.open('rb') as stream:
                            stream.seek(offset)
                            chunk = stream.read(min(8*1024**2,item['size']-offset))
                        if not chunk:
                            raise OSError('Unexpected empty checkpoint read')
                        break
                    except OSError as exc:
                        print('B7_HASH_READ_RETRY',item['name'],offset,attempt,type(exc).__name__,flush=True)
                        if attempt == 2:
                            raise
                        time.sleep(2)
                sha.update(chunk)
                offset += len(chunk)
                if offset % (512*1024**2) == 0:
                    print('B7_HASH_PROGRESS',item['name'],offset,flush=True)
            assert sha.hexdigest() == item['sha256'], item['name']
            checks.append(dict(name=item['name'], sha256=sha.hexdigest()))
    write(args.out/'integrity.json', dict(repo=marker['repo'], revision=marker['revision'],
                                        full_sha256=checks, marker_sha256=hashlib.sha256(
                                            (ROOT/'logs/download_complete.json').read_bytes()
                                        ).hexdigest()))
    os.environ['ROBOT_PLATFORM'] = 'LIBERO'
    os.environ['OPENPI_DATA_HOME'] = '/home/wangxiaoyu/vla/cache/openpi'
    sys.path.insert(0, str(ROOT/'RPent'))
    from rpent.robots.components.pi05_vla_server import Pi05VLAFacade

    started = time.perf_counter()

    class TimedFacade(Pi05VLAFacade):
        def predict(self, obs, options=None):
            torch.cuda.synchronize()
            begin = time.perf_counter()
            result = super().predict(obs, options)
            torch.cuda.synchronize()
            record = dict(
                index=getattr(self, '_b7_index', 0), model_wall_s=time.perf_counter()-begin,
                shape=list(result.shape), finite=bool(__import__('numpy').isfinite(result).all()),
                image_shapes={k:None if obs.get(k) is None else list(obs[k].shape)
                              for k in ['main_images','wrist_images','states']},
                peak_allocated_mib=torch.cuda.max_memory_allocated()/1024**2,
            )
            self._b7_index = record['index']+1
            with (args.out/'requests.jsonl').open('a') as stream:
                stream.write(json.dumps(record)+'\n')
            return result

    facade = TimedFacade(model_path=str(checkpoint), embodiment='libero')
    write(args.out/'ready.json', dict(
        pid=os.getpid(), pci=actual, port=args.port, load_s=time.perf_counter()-started,
        checkpoint=marker['repo'], revision=marker['revision'],
        endpoint=f'http://127.0.0.1:{args.port}', synthetic_warmup=False,
    ))
    print('B7_VLA_READY', flush=True)
    facade.serve(transport='http', host='127.0.0.1', port=args.port)


if __name__ == '__main__':
    main()
