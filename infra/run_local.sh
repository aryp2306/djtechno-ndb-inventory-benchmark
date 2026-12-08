#!/usr/bin/env bash
# Use on a machine with Docker Compose, Python and internet access.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -f .env ]]; then echo 'Copy .env.example to .env and update the password'; exit 1; fi
if ! command -v docker >/dev/null; then echo 'Docker is not installed'; exit 1; fi
python3 -m pip install -r requirements.txt
python3 src/generate_dataset.py
# Sequential startup as recommended by Oracle documentation.
docker compose up -d management
sleep 6
docker compose up -d ndb1 ndb2
sleep 15
docker compose up -d sql1 sql2 baseline
printf '\nCheck service logs/status, then run:\n'
printf 'python3 src/prepare_db.py --target baseline\n'
printf 'python3 src/prepare_db.py --target ndb\n'
printf 'for target in baseline ndb; do for workers in 1 4 16; do for run in 1 2 3; do python3 src/benchmark.py --target "$target" --workers "$workers" --run "$run" --scenario normal --duration 30 --output "artifacts/benchmark_${target}_${workers}_${run}.csv"; done; done; done\n'
printf 'python3 src/check_integrity.py --target baseline\n'
printf 'python3 src/check_integrity.py --target ndb\n'
printf 'python3 src/summarize.py\n'
