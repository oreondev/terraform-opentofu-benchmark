#!/bin/bash
# S3-backend run against an S3-compatible endpoint (S3_ENDPOINT, default http://localhost:4601).
# Create the bucket first: aws --endpoint-url $S3_ENDPOINT s3 mb s3://bench-state
set -euo pipefail
cd "$(dirname "$0")"
export BENCH_BACKEND=s3
for n in 1000 5000 10000 20000; do python3 run.py flat $n 3; done
python3 run.py foreach 10000 3
python3 run.py modules 10000 3
echo ALL-DONE
