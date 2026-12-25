#!/usr/bin/env bash
# Usage: scripts/scale-ues.sh <phones>   (1-10, there are 10 subscribers)
set -euo pipefail
count=${1:?give the number of simulated phones, 1 to 10}
[[ "$count" =~ ^[0-9]+$ && "$count" -ge 1 && "$count" -le 10 ]] || { echo "count must be 1 to 10" >&2; exit 2; }
helm upgrade ueransim-gnb oci://registry-1.docker.io/gradiantcharts/ueransim-gnb --version 0.2.6 \
  --namespace open5gs --values helm/ueransim-values.yaml --set ues.count="$count" --wait --timeout 10m
kubectl -n open5gs rollout status deployment/ueransim-gnb-ues --timeout=180s
echo "Now running $count simulated phones. Test with: pytest tests --ues $count"
