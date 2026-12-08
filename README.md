# djtechno-ndb-inventory-benchmark

Reproducible evaluation framework for comparing a centralized **MySQL InnoDB** baseline (B0) with **MySQL NDB Cluster** (B1) under multi-branch inventory transaction workloads.

This repository contains the artifacts for the article:

> A. Prabowo and Wagiyah, "Perancangan Kerangka Uji Reprodusibel MySQL NDB Cluster untuk Transaksi Persediaan Multicabang," *Djtechno: Jurnal Teknologi Informasi*, 2026.

Archived version (Zenodo): **DOI: _to be added after the first release_**

> **Status.** The article reports *software validation only*: the dataset generator, the percentile function, and the transaction logic on SQLite. Performance and fault-tolerance measurements on a real MySQL NDB Cluster have **not** been completed yet. This repository provides the protocol and scripts for those measurements.

## Contents

| Path | Purpose |
|---|---|
| `src/generate_dataset.py` | synthetic dataset generator (seed `20261024`: 4 branches, 100 products, 400 inventory rows) with SHA-256 manifest |
| `src/prepare_db.py` | creates the schema and loads the dataset into a target (`baseline` or `ndb`); **drops existing tables in schema `supplylab`** |
| `src/benchmark.py` | workload client with a per-operation event log (70% read, 20% order, 10% restock), optional client-side `--failover` |
| `src/check_integrity.py` | balance-conservation and non-negative-stock audit (Equations 3 and 4 in the article) |
| `src/check_sql_nodes.py`, `src/check_environment.py` | endpoint and environment checks |
| `src/summarize.py`, `src/create_report.py` | aggregate only the result files that actually exist |
| `tests/` | unit tests (Python `unittest`) |
| `compose.yaml`, `infra/` | Docker Compose topology, NDB `mysql-cluster.cnf`, `my.cnf`, start and failure-injection scripts |
| `artifacts/dataset/` | the synthetic dataset used in the article, `dataset_manifest.json`, `SHA256SUMS` |

Topology: B0 = `mysql:8.0` (port 3306); B1 = `container-registry.oracle.com/mysql/community-cluster:8.0` with 1 management node, 2 data nodes (`NoOfReplicas=2`, one node group), and 2 SQL nodes (ports 3307 and 3308). All ports are bound to `127.0.0.1`.

## 1. Reproduce the software validation (no Docker needed)

```bash
python3 -m unittest discover -s tests -v        # expected: Ran 4 tests ... OK
cd artifacts/dataset && sha256sum -c SHA256SUMS  # expected: 3 x OK
```

You can also regenerate the dataset and compare it:

```bash
python3 src/generate_dataset.py --output /tmp/dataset && (cd /tmp/dataset && sha256sum -c "$OLDPWD/artifacts/dataset/SHA256SUMS")
```

The CSV files use CRLF line endings (Python `csv` default). `.gitattributes` keeps them byte-identical so the hashes match.

| Test | Checks |
|---|---|
| `test_determinism_and_row_counts` | identical hashes for the same seed, row counts, minimum stock, uniqueness of 400 branch-product keys |
| `test_invalid_sizes` | invalid sizes (e.g. zero branches) raise `ValueError` |
| `test_1000_transactions_and_conservation` | 1,000 SQLite transactions: 699 orders, 301 restocks, total stock 200,000 → 199,602, unique `request_id` |
| `test_order_and_interpolation` | percentile function: p50 = 3, p95 = 4.8, `None` for empty input |

## 2. Run the cluster experiments (protocol)

Requirements: Docker with `docker compose`, at least 8 GiB RAM, Python 3.10+, `pip install -r requirements.txt`.

```bash
cp .env.example .env            # set a strong local MYSQL_ROOT_PASSWORD
python3 src/generate_dataset.py
bash infra/run_local.sh
docker compose exec management ndb_mgm -e SHOW
python3 src/prepare_db.py --target baseline
python3 src/prepare_db.py --target ndb
```

Normal benchmark (T1), three repetitions per concurrency level:

```bash
for target in baseline ndb; do
  for workers in 1 4 16; do
    python3 src/prepare_db.py --target "$target"
    for run in 1 2 3; do
      python3 src/benchmark.py --target "$target" --workers "$workers" --run "$run" \
        --scenario normal --duration 30 --warmup 5 \
        --output "artifacts/benchmark_${target}_${workers}_${run}.csv"
    done
    python3 src/check_integrity.py --target "$target"
  done
done
python3 src/summarize.py
```

Data-node failure (T2), run separately:

```bash
python3 src/prepare_db.py --target ndb
python3 src/benchmark.py --target ndb --workers 8 --duration 90 --warmup 10 \
  --failover --scenario one_data_node_failure --run 1 \
  --output artifacts/benchmark_ndb_failure_1.csv
# in a second terminal while the benchmark runs:
bash infra/inject_failure.sh
```

SQL-node failure (T3): stop `sql1` with `docker compose stop sql1` during a `--failover` run, then restart it and record the timestamps. Do not combine T2 and T3.

Record for every run: `SELECT VERSION();`, `ndb_mgm -e SHOW`, `docker image inspect <image> --format '{{.Id}}'`, CPU, and RAM. The 8.0 tag does not pin a patch release.

Client failover (`--failover`): initial endpoint = worker index mod 2; on an exception the client closes the connection, switches endpoint, and retries passively (at most 3 attempts per operation; back-off 30 ms and 60 ms); `connect_timeout=5`, `read_timeout=15`, `write_timeout=15` s; before retrying a write it checks whether the `request_id` was already committed. This is application-level policy, **not** automatic NDB failover.

## Limitations

- All containers run on one host. This does not represent hardware failure or WAN latency between regions.
- Oracle ended support for MySQL 8.0 in April 2026. The 8.0 series is kept so the published artifacts stay reproducible; re-running the protocol on MySQL 8.4 LTS is future work.
- All data are synthetic and contain no personal or company information.

## License and citation

MIT License (`LICENSE`). Citation metadata: `CITATION.cff`.
