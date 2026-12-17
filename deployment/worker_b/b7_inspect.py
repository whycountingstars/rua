import argparse
import base64
import hashlib
import json
from pathlib import Path

from b2_manage import keepalive, node_connection

PYTHON='/mnt/conda/wangxiaoyu/rua/env/bin/python'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    code="""import importlib.util,json,hashlib,base64
from pathlib import Path
spec=importlib.util.find_spec('rlinf')
root=Path(next(iter(spec.submodule_search_locations)))
output={}
for directory in [root/'models/embodiment/openpi',root/'models/embodiment/openpi_rlinf']:
 if directory.is_dir():
  for p in directory.rglob('*.py'):
   raw=p.read_text()
   words=['predict_action_batch','num_action_chunks','sample_actions','action_horizon','get_model']
   if any(word in raw for word in words):
    output[str(p)]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'text':raw,
                   'base64':base64.b64encode(p.read_bytes()).decode()}
for name in ['pi05_vla_server.py','pi05_vla_client.py']:
 p=Path('/home/wangxiaoyu/rua/RPent/rpent/robots/components')/name
 output[str(p)]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'text':p.read_text(),
                 'base64':base64.b64encode(p.read_bytes()).decode()}
print(json.dumps(output))
"""
    with node_connection('204') as node:
        keepalive(node)
        stdin,stdout,stderr=node.exec_command('timeout 60 '+PYTHON+' -',timeout=70)
        stdin.write(code)
        stdin.channel.shutdown_write()
        raw,error=stdout.read(),stderr.read()
        if stdout.channel.recv_exit_status():
            raise RuntimeError(error.decode())
    result=json.loads(raw)
    (args.out/'sources.json').write_text(json.dumps(result,indent=2))
    for index,(name,value) in enumerate(result.items()):
        target=args.out/f'{index:02}_{Path(name).name}'
        target.write_bytes(base64.b64decode(value['base64']))
        assert hashlib.sha256(target.read_bytes()).hexdigest()==value['sha256']
    print(json.dumps(dict(files=len(result),out=str(args.out))))


if __name__=='__main__':
    main()
