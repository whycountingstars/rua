set -eu
. /usr/local/bin/SCI_NET on >/dev/null
for mode in proxy direct; do
  if test "$mode" = direct; then extra='--noproxy *'; else extra=''; fi
  (python3 - "$mode" <<'PY'
import subprocess,sys
mode=sys.argv[1]
args=['curl','-q','-4','-sSL','--connect-timeout','10','--max-time','35','-o','/dev/null','-w',f'{mode} status=%{{http_code}} bytes=%{{size_download}} time=%{{time_total}}\n']
if mode=='direct': args.extend(['--noproxy','*'])
args+=['https://huggingface.co/DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B/resolve/0f8014190d645392e9da2859f087e7b200849935/LICENSE']
r=subprocess.run(args,capture_output=True,text=True); print(r.stdout,flush=True)
PY
  ) &
done
wait
