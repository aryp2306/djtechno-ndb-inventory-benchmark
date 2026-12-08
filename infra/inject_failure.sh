#!/usr/bin/env bash
# In a disposable lab ONLY. Run while benchmark.py --target ndb --failover is active.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p artifacts
printf 'start_failure_utc=%s\n' "$(date -u +%FT%TZ)" | tee -a artifacts/failure_log.txt
docker compose stop ndb1
sleep 15
printf 'restart_utc=%s\n' "$(date -u +%FT%TZ)" | tee -a artifacts/failure_log.txt
docker compose start ndb1
printf 'recovery_command_utc=%s\n' "$(date -u +%FT%TZ)" | tee -a artifacts/failure_log.txt
