#!/usr/bin/env bash
# Disposable GitHub Actions runner, never production. Fails immediately if a real engine is unavailable.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
mkdir -p artifacts
export COMPOSE_PROJECT_NAME=ndb-inventory-benchmark
: "${MYSQL_ROOT_PASSWORD:?Set a unique ephemeral password for CI}"
printf 'MYSQL_ROOT_PASSWORD=%s\n' "$MYSQL_ROOT_PASSWORD" > .env
chmod 600 .env
cleanup() {
  result=$?
  docker compose ps > artifacts/docker_ps_final.txt 2>&1 || true
  docker compose logs --no-color --tail=400 management ndb1 ndb2 sql1 sql2 baseline > artifacts/container_logs_tail.txt 2>&1 || true
  docker compose down --volumes --remove-orphans >/dev/null 2>&1 || true
  exit "$result"
}
trap cleanup EXIT
python3 -m unittest discover -s tests -v 2>&1 | tee artifacts/unit_tests.txt
python3 src/generate_dataset.py > artifacts/dataset_generation.json
python3 src/check_environment.py > artifacts/environment_ci.json
uname -a > artifacts/system_environment.txt
python3 --version >> artifacts/system_environment.txt
docker version --format '{{.Server.Version}}' >> artifacts/system_environment.txt
docker compose version >> artifacts/system_environment.txt
# First initialize SQL2 as an isolated local MySQL server with NDB explicitly disabled.
# The Oracle NDB container entrypoint creates root accounts during first initialization.
# Initializing two fresh SQL nodes against the live NDB metadata caused ERROR 1396
# in CI runs 1 and 2. Independent local initialization avoids this bootstrap conflict.
# Only AFTER its own /var/lib/mysql has been initialized do we attach SQL2 to NDB.
# The initialized SQL2 storage volume is reused by docker compose up below.
seed_name="ndb-sql2-seed"
docker rm -f "$seed_name" >/dev/null 2>&1 || true
docker compose run -d --no-deps --name "$seed_name" sql2 mysqld --skip-ndbcluster
seed_ready=0
for i in $(seq 1 90); do
  if docker exec -e MYSQL_PWD="$MYSQL_ROOT_PASSWORD" "$seed_name" mysql --protocol=socket -uroot -e 'SELECT 1' >/dev/null 2>&1; then
    seed_ready=1; break
  fi
  sleep 3
done
if [ "$seed_ready" -ne 1 ]; then
  docker logs "$seed_name" > artifacts/sql2_seed_failure.log 2>&1 || true
  echo 'SQL2 standalone initialization failed before connecting to NDB' >&2
  exit 5
fi
docker logs "$seed_name" > artifacts/sql2_seed_success.log 2>&1 || true
docker stop "$seed_name" >/dev/null
docker rm "$seed_name" >/dev/null
# Strict order for actual NDB components required by Oracle MySQL NDB Docker instructions.
docker compose up -d management
sleep 8
docker compose up -d ndb1 ndb2
sleep 20
# Start SQL nodes sequentially AFTER SQL2 was initialized independently. SQL2's
# entrypoint must now detect its initialized data directory and skip CREATE USER.
docker compose up -d sql1 baseline
for port in 3306 3307; do
  ready=0
  for i in $(seq 1 70); do
    if python3 - "$port" <<'PY'
import sys
sys.path.insert(0,'src')
from db_common import connect
try:
    con=connect(int(sys.argv[1])); con.ping(); con.close()
except Exception:
    sys.exit(1)
PY
    then ready=1; break; fi
    sleep 3
  done
  if [ "$ready" -ne 1 ]; then echo "MySQL port $port did not become ready"; exit 2; fi
done
# sql1 is ready and sql2 has its own pre-initialized local privilege tables.
docker compose up -d sql2
ready=0
for i in $(seq 1 70); do
  if python3 - <<'PYSQL'
import sys
sys.path.insert(0,'src')
from db_common import connect
try:
  con=connect(3308);con.ping();con.close()
except Exception:
  sys.exit(1)
PYSQL
  then ready=1;break;fi
  sleep 3
done
if [ "$ready" -ne 1 ]; then echo 'MySQL SQL2 port 3308 did not become ready'; exit 2; fi
# Confirm we have a real two-node NDB topology, not an InnoDB fallback.
docker compose exec -T management ndb_mgm -e show > artifacts/ndb_topology_before.txt
cat artifacts/ndb_topology_before.txt
grep -q '\[ndbd(NDB)\]' artifacts/ndb_topology_before.txt
grep -q '\[mysqld(API)\]' artifacts/ndb_topology_before.txt
for target in baseline ndb; do
  python3 src/prepare_db.py --target "$target" > "artifacts/schema_${target}.json"
  # A real 2xSQL NDB test must access the same tables from both SQL nodes.
  if [ "$target" = ndb ]; then
    python3 src/check_sql_nodes.py > artifacts/ndb_dual_sql_validation.json
  fi
  for workers in 1 4 16; do
    python3 src/prepare_db.py --target "$target" > "artifacts/schema_${target}_${workers}.json"
    for run in 1 2 3; do
      python3 src/benchmark.py --target "$target" --workers "$workers" --run "$run" \
        --scenario normal --warmup 3 --duration 12 \
        --output "artifacts/benchmark_${target}_${workers}_${run}.csv"
    done
    python3 src/check_integrity.py --target "$target" > "artifacts/integrity_${target}_${workers}.json"
  done
done
# Fault tolerance: two independent scenarios with observable start/stop times.
python3 src/prepare_db.py --target ndb > artifacts/schema_ndb_failure.json
python3 src/benchmark.py --target ndb --workers 8 --run 1 --warmup 4 --duration 55 \
    --failover --scenario data_node_failure \
    --output artifacts/benchmark_ndb_data_node_failure.csv &
pid=$!
sleep 17
printf '%s stop ndb1\n' "$(date -u +%FT%TZ)" >> artifacts/failure_timeline.txt
docker compose stop ndb1
sleep 10
printf '%s start ndb1\n' "$(date -u +%FT%TZ)" >> artifacts/failure_timeline.txt
docker compose start ndb1
wait "$pid"
python3 src/check_integrity.py --target ndb > artifacts/integrity_ndb_data_node_failure.json
docker compose exec -T management ndb_mgm -e show > artifacts/ndb_topology_after_data_node.txt
sleep 12
python3 src/prepare_db.py --target ndb > artifacts/schema_ndb_sql_failure.json
python3 src/benchmark.py --target ndb --workers 8 --run 2 --warmup 4 --duration 55 \
    --failover --scenario sql_node_failure \
    --output artifacts/benchmark_ndb_sql_node_failure.csv &
pid=$!
sleep 17
printf '%s stop sql1\n' "$(date -u +%FT%TZ)" >> artifacts/failure_timeline.txt
docker compose stop sql1
sleep 10
printf '%s start sql1\n' "$(date -u +%FT%TZ)" >> artifacts/failure_timeline.txt
docker compose start sql1
wait "$pid"
python3 src/check_integrity.py --target ndb > artifacts/integrity_ndb_sql_node_failure.json
python3 src/summarize.py
python3 src/create_report.py
printf '\nCI smoke experiments finished with observed SQL/cluster data.\n'
