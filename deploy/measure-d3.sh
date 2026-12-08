#!/usr/bin/env bash
# D3 load check on the VPS as `deploy`: bash measure-d3.sh <source-file>
# Restarts the container, then records response time and peak cgroup memory for one, two and
# three concurrent renders of the same input (the third should get 429).
set -euo pipefail
IN=$1; URL="http://127.0.0.1:8000/api/v1/tracks?filename=$(basename "$IN")"
cg(){ echo /sys/fs/cgroup/system.slice/docker-$(docker inspect -f '{{.Id}}' codemusic-app-1).scope; }
fresh(){ docker restart codemusic-app-1 >/dev/null; for i in $(seq 30); do curl -sf http://127.0.0.1:8000/healthz >/dev/null && break; sleep 1; done; sleep 2; }
one(){ curl -sS -X POST "$URL" -H 'content-type: text/plain' --data-binary @"$IN" -o /tmp/d3-$1.wav -w "req$1 http=%{http_code} bytes=%{size_download} time=%{time_total}s\n"; }
mb(){ awk '{printf "%.0f MiB", $1/1048576}' "$1"; }
echo "host: $(nproc) vCPU, $(free -m | awk '/Mem/{print $2}') MiB RAM, $(uname -r)"
for n in 1 2; do
  fresh; C=$(cg); echo "--- $n concurrent; idle after restart: $(mb $C/memory.current)"
  for r in $(seq $n); do one $r & done; wait
  echo "peak: $(mb $C/memory.peak)"
done
fresh; C=$(cg); echo "--- 3 concurrent (expect one 429)"
for r in 1 2 3; do one $r & sleep 0.2; done; wait
echo "peak: $(mb $C/memory.peak)"
cmp /tmp/d3-1.wav /tmp/d3-2.wav && echo "identical outputs"; rm -f /tmp/d3-*.wav
