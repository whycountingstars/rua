import hashlib
import json
import tarfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def main():
    source=ROOT/'external/LIBERO-PRO'
    out=ROOT/'runs/B8_sim_package_20261204'
    out.mkdir(exist_ok=False)
    files=set()
    for path in source.rglob('*'):
        if path.is_file() and '__pycache__' not in path.parts and '.git' not in path.parts:
            relative=path.relative_to(source)
            if (path.suffix in {'.py','.bddl','.pruned_init'} or
                relative.as_posix() in {'pyproject.toml','LICENSE'}):
                files.add(path)
    assets=source/'liberopro/liberopro/assets'
    for group,names in [
        ('stable_hope_objects',['alphabet_soup','butter','cream_cheese','milk',
                                'salad_dressing','tomato_sauce']),
        ('stable_scanned_objects',['basket']),
    ]:
        for name in names:
            files.update(p for p in (assets/group/name).rglob('*') if p.is_file())
    files.update(p for p in (assets/'scenes').glob('*.xml'))
    textures={'tile_grigia_caldera_porcelain_floor.png','martin_novak_wood_table.png',
              'smooth_light_gray_plaster.png','light-gray-floor-tile.png','light-gray-plaster.png'}
    for name in textures:
        path=assets/'textures'/name
        assert path.exists(),path
        files.add(path)
    ordered=sorted(files)
    manifest=[]
    for index in range(0,len(ordered),100):
        path=out/f'package_{index//100:03}.tar.gz'
        with tarfile.open(path,'w:gz',compresslevel=3) as archive:
            for file in ordered[index:index+100]:
                archive.add(file,arcname=file.relative_to(source))
        manifest.append(dict(name=path.name,size=path.stat().st_size,
                             sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    files_manifest=[dict(name=p.relative_to(source).as_posix(),size=p.stat().st_size,
                         sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in ordered]
    (out/'parts.json').write_text(json.dumps(manifest,indent=2))
    (out/'files.json').write_text(json.dumps(files_manifest,indent=2))
    print(json.dumps(dict(files=len(ordered),bytes=sum(p['size'] for p in manifest),
                         parts=len(manifest))))


if __name__=='__main__':
    main()
