import argparse
import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    manifests=[]
    sources=[]
    for i,wheel in enumerate(sorted(args.source.glob('*.whl'))):
        assert 'win_' not in wheel.name
        path=args.out/f'mpl_{i:03}.tar.gz'
        with zipfile.ZipFile(wheel) as source,tarfile.open(path,'w:gz') as target:
            for name in source.namelist():
                if name.endswith('/'):
                    continue
                raw=source.read(name)
                info=tarfile.TarInfo(name)
                info.size=len(raw)
                target.addfile(info,io.BytesIO(raw))
        manifests.append(dict(name=path.name,size=path.stat().st_size,
                              sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        sources.append(dict(name=wheel.name,sha256=hashlib.sha256(wheel.read_bytes()).hexdigest()))
    (args.out/'parts.json').write_text(json.dumps(manifests,indent=2))
    (args.out/'sources.json').write_text(json.dumps(sources,indent=2))
    print(json.dumps(dict(parts=len(manifests),bytes=sum(p['size'] for p in manifests))))


if __name__=='__main__':
    main()
