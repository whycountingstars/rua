set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_DELIVERY=$RC_CODE/overnight_20261212/logiv_delivery
"$RC_ENV/env/bin/python" "$RC_DELIVERY/B_bridge/prepare_logiv_execution.py" \
 --source "$RC_CODE/sources/B_CompileOnce" \
 --tarball "$RC_CODE/robotwin-official-6dde571.tar.gz" \
 --logiv-source "$RC_DELIVERY/LOGIV" \
 --dependencies "$RC_DELIVERY/logiv_dependencies" \
 --assets "$RC_CODE/assets" \
 --reference-campaign "$RC_CODE/F_pilot/campaign" \
 --work "$RC_CODE/overnight_20261212/logiv_v1" \
 --tools "$RC_CODE/overnight_20261212/logiv_tools_v1" \
 --seeds 100001 100003 \
 --clip-path "$RC_CODE/downloads/ViT-B-32.pt" \
 --device-uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c \
 --model gpt-4o \
 --key-env RUA_LOCAL_RELAY \
 --base-url-env RUA_LOCAL_RELAY_URL
