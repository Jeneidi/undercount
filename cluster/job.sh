#!/bin/bash
#SBATCH -p backfill2
#SBATCH --gres=gpu:ada4500:1
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH -t 3:55:00
#SBATCH --requeue
#SBATCH --open-mode=append
#SBATCH -o logs/%x-%j.log
# Serve an open model on one GPU and run the benchmark against it. Finished runs are kept, so resubmitting is safe.
# Env: MODEL (folder), NAME, VLLM (python with vllm), ARGS (for bench.run), EXTRA (for vllm)
cd "$SLURM_SUBMIT_DIR"
export TIKTOKEN_ENCODINGS_BASE="$PWD/models/encodings" HF_HUB_OFFLINE=1 VLLM_NO_USAGE_STATS=1 PYTHONUNBUFFERED=1 LANGSMITH_TRACING=false
PORT=$((20000 + SLURM_JOB_ID % 20000))
hostname; date
[ -e data/undercount.duckdb ] || .venv/bin/python -m undercount.frozen load || exit 1 # login nodes may be too old for DuckDB
"$VLLM" -m vllm.entrypoints.openai.api_server --model "$MODEL" --served-model-name "$NAME" --host 127.0.0.1 --port $PORT \
  --enable-auto-tool-choice --tool-call-parser ${PARSER:-openai} --max-model-len 32768 --gpu-memory-utilization 0.92 $EXTRA > logs/server-$SLURM_JOB_ID.log 2>&1 &
SERVER=$!
until curl -sf http://127.0.0.1:$PORT/health > /dev/null; do
  kill -0 $SERVER 2>/dev/null || { echo "server died"; tail -40 logs/server-$SLURM_JOB_ID.log; exit 1; }
  sleep 5
done
echo "server up $(date)"
.venv/bin/python -m bench.run --model "$NAME" --base-url http://127.0.0.1:$PORT/v1 $ARGS; rc=$?
kill $SERVER; echo "EXIT $rc $(date)"; exit $rc
