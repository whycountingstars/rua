import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def main():
    out=ROOT/'runs/B8_offline_deps_20261204'
    out.mkdir(exist_ok=False)
    entries={}
    for path in (ROOT/'runs/B8_linux_wheels_20261204').glob('*.whl'):
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if not name.endswith('/'):
                    entries[name]=archive.read(name)
    suite=ROOT/'runs/B8_wheels_20261204/robosuite-1.5.2-py3-none-any.whl'
    with zipfile.ZipFile(suite) as archive:
        for name in archive.namelist():
            if name.endswith('/'):
                continue
            if 'models/assets/' not in name or any(v in name for v in [
                'models/assets/robots/panda/','models/assets/grippers/panda/',
                'models/assets/grippers/robotiq85/','models/assets/bases/null_mount/',
                'models/assets/bases/rethink_mount/','models/assets/arenas/',
                'models/assets/textures/']):
                entries[name]=archive.read(name)
    for name in ['bddl','gym']:
        source=ROOT/'.venv/Lib/site-packages'/name
        for path in source.rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix!='.pyc':
                entries[name+'/'+path.relative_to(source).as_posix()]=path.read_bytes()
    for path in (ROOT/'runs/B8_wheels_20261204').glob('*.whl'):
        if path.name.startswith('easydict'):
            with zipfile.ZipFile(path) as archive:
                entries.update({n:archive.read(n) for n in archive.namelist()
                                if not n.endswith('/')})
    extra=ROOT/'external/LIBERO-PRO/liberopro/liberopro/assets/scenes/living_room'
    for path in extra.rglob('*'):
        if path.is_file():
            entries['EXTRA_ASSETS/scenes/living_room/'+path.relative_to(extra).as_posix()]=path.read_bytes()
    parts=[]
    batch=[]
    total=0
    for name,raw in sorted(entries.items()):
        batch.append((name,raw))
        total+=len(raw)
        if total>=4*1024**2:
            parts.append(batch)
            batch=[]
            total=0
    if batch:
        parts.append(batch)
    manifest=[]
    for index,batch in enumerate(parts):
        path=out/f'deps_{index:03}.tar.gz'
        with tarfile.open(path,'w:gz',compresslevel=3) as archive:
            for name,raw in batch:
                info=tarfile.TarInfo(name)
                info.size=len(raw)
                archive.addfile(info,io.BytesIO(raw))
        manifest.append(dict(name=path.name,size=path.stat().st_size,
                             sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    (out/'parts.json').write_text(json.dumps(manifest,indent=2))
    (out/'sources.json').write_text(json.dumps(dict(
        base='Existing remote environment unchanged; isolated PYTHONPATH overlay',
        packages=dict(numpy='1.26.4 linux wheel',mujoco='3.3.0 linux wheel',
                      robosuite='1.5.2 official wheel filtered to Panda rendering assets',
                      gym='0.25.2 pure Python from local verified environment',
                      bddl='3.6.0 pure Python from local verified environment'),
        excluded='Other robot meshes, no executable native Windows packages',
        entries=len(entries),total_compressed_bytes=sum(p['size'] for p in manifest),
    ),indent=2))
    print(json.dumps(dict(parts=len(parts),bytes=sum(p['size'] for p in manifest))))


if __name__=='__main__':
    main()
