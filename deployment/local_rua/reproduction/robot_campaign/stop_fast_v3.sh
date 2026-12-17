set -u
for session in rua-fast-model-v3-20261212 rua-fast-original-v3-20261212 rua-fast-shared-v3-20261212; do
  tmux kill-session -t "$session" 2>/dev/null || true
done
echo stopped_task_owned_fast_v3
