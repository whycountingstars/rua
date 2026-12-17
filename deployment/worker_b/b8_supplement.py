import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def main():
    out=ROOT/'runs/B8_deps_supplement_20261204'
    out.mkdir(exist_ok=False)
    source=ROOT/'runs/B8_wheels_20261204/robosuite-1.5.2-py3-none-any.whl'
    path=out/'supplement_000.tar.gz'
    entries={}
    with zipfile.ZipFile(source) as archive:
        for name in archive.namelist():
            if name.endswith('/'):
                continue
            if ('models/assets/grippers/meshes/panda_gripper/' in name or
                'models/assets/' in name and name.endswith('.xml')):
                entries[name]=archive.read(name)
    with tarfile.open(path,'w:gz',compresslevel=3) as archive:
        for name,raw in entries.items():
            info=tarfile.TarInfo(name)
            info.size=len(raw)
            archive.addfile(info,io.BytesIO(raw))
    (out/'parts.json').write_text(json.dumps([dict(
        name=path.name,size=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest()
    )],indent=2))
    print(json.dumps(dict(files=len(entries),bytes=path.stat().st_size)))


if __name__=='__main__':
    main()
