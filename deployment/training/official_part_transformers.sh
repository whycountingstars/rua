set -eu
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY
cat > "$PART_ROOT/transformers_compat.py" <<'PY'
import concurrent.futures,hashlib,io,json,pathlib,urllib.request,zipfile
root=pathlib.Path('/mnt/conda/wangxiaoyu/rua/official_parts_20261209')
def get(item):
 name,version=item
 with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/{version}/json',timeout=15) as response:
  metadata=json.load(response)
 def usable(row):
  n=row['filename']
  return n.endswith('none-any.whl') or (name=='tokenizers' and 'cp311' in n and 'manylinux' in n and 'x86_64' in n)
 wheel=next(row for row in metadata['urls'] if usable(row))
 with urllib.request.urlopen(wheel['url'],timeout=30) as response:
  blocks=[]
  while block:=response.read(1024*1024):blocks.append(block)
  raw=b''.join(blocks)
 assert hashlib.sha256(raw).hexdigest()==wheel['digests']['sha256']
 with zipfile.ZipFile(io.BytesIO(raw)) as archive:archive.extractall(root/'deps')
 result={'wheel':wheel['filename'],'sha256':hashlib.sha256(raw).hexdigest()}
 print(json.dumps(result),flush=True)
 return result
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 rows=list(pool.map(get,[('transformers','4.40.2'),('tokenizers','0.19.1'),('huggingface-hub','0.23.4')]))
(root/'transformers_compat.json').write_text(json.dumps(rows,indent=2))
PY
tmux new-session -d -s rua-part-compat "env -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY timeout 300 python3 -u '$PART_ROOT/transformers_compat.py' > '$PART_ROOT/transformers_compat.log' 2>&1"
printf 'STARTED rua-part-compat\n'
