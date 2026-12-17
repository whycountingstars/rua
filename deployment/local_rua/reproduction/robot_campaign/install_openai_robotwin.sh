set -e
ENVROOT=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
"$ENVROOT/env/bin/python" -m pip install --disable-pip-version-check openai
"$ENVROOT/env/bin/python" -c 'import openai,curobo,sapien; print(openai.__version__, curobo.__file__, sapien.__file__)'
