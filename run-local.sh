#!/bin/bash
# Local-state run. Terraform create time grows with the square of the resource count here, so 5,000 is the practical limit (~15 min per create).
set -euo pipefail
cd "$(dirname "$0")"
for n in 1000 5000; do python3 run.py flat $n 3; done
echo ALL-DONE
