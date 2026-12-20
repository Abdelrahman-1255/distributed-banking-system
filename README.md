# Distributed Bank: CockroachDB transfer system

A simple banking transfer system on a 3-node CockroachDB (v23.1) cluster behind
HAProxy, with a Python REST API (FastAPI + psycopg 3). Built for the
Distributed Database Systems final project, from the course's starter template.

## Architecture

```
 clients / load test
        │  HTTP
        ▼
  FastAPI (app/api.py, 4 workers)
        │  psycopg3 connection pool
        ▼
  HAProxy :26257  ── health checks /health?ready=1 every 2s
   │      │      │
 roach1 roach2 roach3     (3 replicas of every range, Raft consensus)
```

- **HAProxy** round-robins new connections across the nodes and stops routing to a node
  that fails its health check.
- The connection string lists the nodes' direct ports after HAProxy, so if HAProxy itself
  is down the driver connects to a node directly.
- Every range is replicated 3 times. With one node down the other two still form a Raft
  majority, so reads and writes continue.

## Project layout

| Path | What it is |
|---|---|
| `db/schema.sql` | Tables, constraints, indexes, range pre-splitting |
| `db/seed.sql` | 50 customers, 100 accounts × 10,000 EGP |
| `docs/ERD.md` | Entity-relationship diagram (Mermaid) and invariants |
| `app/db.py` | Connection pool, failover, `run_transaction()` retry loop |
| `app/bank.py` | Banking logic: idempotent transfers, ledger, audit |
| `app/api.py` | REST API |
| `scripts/init_db.py` | Creates the database and loads schema + seed |
| `tests/test_bank.py` | Integration tests against the live cluster |
| `loadtest/loadtest.py` | Concurrent load test with optional node kill |
| [docs/benchmarks](docs/benchmarks) | Recorded steady-load and node-failure measurements |

## Running it

Requires Docker and Python 3.10+.

```bash
docker compose up -d                       # 3 CockroachDB nodes + HAProxy
python -m venv .venv
source .venv/bin/activate                  # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r app/requirements.txt
python scripts/init_db.py                  # --reset to start from scratch
python -m uvicorn api:app --app-dir app --port 8000 --workers 4
```

- API docs (Swagger): http://localhost:8000/docs
- CockroachDB admin UI: http://localhost:8080
- HAProxy stats: http://localhost:8404

Tests (with the cluster running): `pytest -v tests`

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | Returns the node that served the request |
| POST | `/customers` | `{full_name, email}`; idempotent on email |
| POST | `/accounts` | `{id?, customer_id, initial_balance, currency}`; idempotent on id |
| GET | `/accounts?limit=100` | List accounts |
| GET | `/accounts/{id}` | Balance |
| GET | `/accounts/{id}/ledger` | Debit/credit history |
| POST | `/transfers` | `{id, from_account_id, to_account_id, amount}`: **201** applied, **200** already applied (replay), **404** unknown account, **409** id reused for a different transfer, **422** insufficient funds or invalid input |
| GET | `/transfers/{id}` | Look up a transfer |
| GET | `/stats` | Total balance, counts, unbalanced ledger entries, retry counters |

### Try a transfer and replay it

Run this Python example against a fresh local seed. It moves 150 EGP between two
accounts and repeats the request. The second response should show
`replayed: true` and the balances should change only once.

```python
import uuid
import requests

api = "http://localhost:8000"
sender, receiver = requests.get(f"{api}/accounts?limit=2", timeout=10).json()["accounts"]
payment = {
    "id": str(uuid.uuid4()),
    "from_account_id": sender["id"],
    "to_account_id": receiver["id"],
    "amount": "150.00",
}
for _ in range(2):
    response = requests.post(f"{api}/transfers", json=payment, timeout=30)
    response.raise_for_status()
    print(response.status_code, response.json())
```

## How failed transactions are handled

### 1. Retry on failed serialization
CockroachDB runs every transaction at SERIALIZABLE isolation. When two
transactions conflict it aborts one with SQLSTATE `40001` and expects the client
to retry. `db.run_transaction()` reruns the whole transaction with exponential
backoff and full jitter, up to 10 retries after the first attempt.

To keep retries rare under contention, `bank.transfer()` first locks both account rows
with `SELECT … FOR UPDATE` in a fixed order (by id). Without this, transfers A→B
and B→A lock the rows in opposite orders and keep aborting each other: our
concurrency test ran out of retries before this change and passes reliably after it.

### 2. Idempotent sends
The client generates each transfer's UUID, and that UUID is the transfers table's primary key.
The transfer first claims it with `INSERT … ON CONFLICT (id) DO NOTHING`:

- If the insert claims the id, the transfer runs (debit, credit, two ledger rows) in the same transaction.
- If the id already exists with the same details, nothing changes and the API returns 200 `replayed: true`.
- If the id already exists with different details, the API returns 409.

This makes retrying after an **ambiguous commit** (SQLSTATE `40003`, or the
connection dying before the commit acknowledgement arrives) safe: money is never
moved twice. The load test resends 10% of transfers with the same id to prove it.

### 3. Connection failover
- HAProxy health-checks each node every 2s and stops routing to dead nodes.
- The pool validates connections before handing them out and recycles them every 60s.
- Connection errors (`OperationalError`, `AdminShutdown`) are retryable, so a
  transaction cut off by a dying node is rerun on a healthy one.
- If HAProxy is down, the DSN falls back to the nodes' direct ports.

## Distributed schema design

- **UUID primary keys** rather than SERIAL. Sequential keys would send every insert
  to the last range, making one node a write hotspot; random UUIDs spread writes across ranges.
- **Pre-split and scatter**: every table is split into 4 ranges over the UUID keyspace
  and scattered, so leaseholders start out spread over all nodes.
- **DECIMAL(15,2)** for money, with CHECK constraints: `balance >= 0`, `amount > 0`, and no transfer from an account to itself.
- **Double-entry ledger**: each transfer writes a debit and a credit whose sum is 0, which makes the data auditable.

## Load and stress testing

```bash
# steady load: 32 concurrent clients for 60s
python loadtest/loadtest.py --workers 32 --duration 60

# take a node down mid-run and bring it back
python loadtest/loadtest.py --duration 90 --kill-node roach2 --kill-at 20 --restart-at 55
```

The script prints a per-second timeline, latency percentiles, which node served each request,
how many range leaseholders each node holds, and whether the total balance stayed the same.

### Results (3 nodes, 32 clients, laptop with Docker Desktop)

Raw numbers are in [steady.json](docs/benchmarks/steady.json) and [node_kill.json](docs/benchmarks/node_kill.json).

**Steady load, 60s**

| Metric | Value |
|---|---|
| Throughput | ~104 successful HTTP requests/s, including 94.6 new transfers/s, 0 failed |
| Latency p50 / p95 / p99 | 131 / 1292 / 2098 ms |
| Requests served per node | n1: 2121, n2: 1979, n3: 2143 |
| Leaseholders per node | n1: 2, n2: 7, n3: 7 |
| Replayed requests answered 200 | 567 / 567 |
| Money conserved | yes |

**Node 2 stopped at t=20s and restarted at t=55s (90s run)**

| Metric | Value |
|---|---|
| Requests | 7,834, **0 failed** |
| Behavior | No transfer completed for ~5s while leases on node 2 expired and moved to nodes 1 and 3; then full throughput on 2 nodes |
| Requests served per node | n1: 3748, n2: 442, n3: 3644 (node 2 regains traffic gradually as pooled connections are recycled) |
| Money conserved | yes; no unbalanced ledger entries |

The short stall after a node dies is expected: CockroachDB has to wait for the
dead node's range leases to expire before another replica can take over.
Requests during that window are held, not failed.

## Reset

```bash
docker compose down -v    # deletes all data
```
