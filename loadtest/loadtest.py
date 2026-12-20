"""
Load test and chaos test for the banking API.

Many threads send random transfers between the seeded accounts at the same
time. Some requests are deliberately sent twice with the same id to prove the
API is idempotent. Optionally a CockroachDB node is stopped part-way through
(and started again later) to show the app keeps working.

    # API must be running:  cd app && uvicorn api:app --port 8000 --workers 4
    python loadtest/loadtest.py --workers 32 --duration 60
    python loadtest/loadtest.py --duration 90 --kill-node roach2 --kill-at 20 --restart-at 60

At the end it prints throughput, latency percentiles, how the requests were
spread across CockroachDB nodes, how range leaseholders are spread, and
checks that the total amount of money did not change.
"""
import argparse
import collections
import json
import os
import random
import statistics
import subprocess
import threading
import time
import uuid
from decimal import Decimal

import psycopg
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SQL_DSN = os.getenv("ADMIN_DATABASE_URL",
                    "postgresql://root@localhost:26257/bank?sslmode=disable&connect_timeout=3")


def compose(*args):
    print(f"\n>>> docker compose {' '.join(args)}", flush=True)
    subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True)


class Results:
    def __init__(self):
        self.lock = threading.Lock()
        self.latencies = []
        self.status = collections.Counter()
        self.nodes = collections.Counter()
        self.per_second = collections.defaultdict(lambda: collections.Counter())
        self.replays_sent = 0
        self.replays_ok = 0

    def record(self, t0, latency, status, node):
        with self.lock:
            self.latencies.append(latency)
            self.status[status] += 1
            if node is not None:
                self.nodes[node] += 1
            self.per_second[int(time.time() - t0)][status] += 1


def worker(args, accounts, results, stop, t0):
    session = requests.Session()
    while not stop.is_set():
        a, b = random.sample(accounts, 2)
        body = {"id": str(uuid.uuid4()), "from_account_id": a, "to_account_id": b,
                "amount": str(Decimal(random.randint(1, 5000)) / 100)}
        # Resend the same request (same id) a second time for some fraction:
        # simulates a client that timed out and retried.
        sends = 2 if random.random() < args.duplicate_rate else 1
        for i in range(sends):
            start = time.perf_counter()
            try:
                r = session.post(f"{args.url}/transfers", json=body, timeout=30)
                status = r.status_code
                node = r.json().get("node") if status in (200, 201) else None
            except requests.RequestException as e:
                status, node = type(e).__name__, None
            results.record(t0, time.perf_counter() - start, status, node)
            if i == 1:
                with results.lock:
                    results.replays_sent += 1
                    results.replays_ok += status == 200


def leaseholders():
    with psycopg.connect(SQL_DSN, autocommit=True) as conn:
        return conn.execute(
            """SELECT lease_holder, count(*) FROM [SHOW RANGES FROM DATABASE bank WITH DETAILS]
               GROUP BY lease_holder ORDER BY lease_holder""").fetchall()


def pct(values, p):
    return sorted(values)[min(len(values) - 1, int(len(values) * p))] * 1000


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--workers", type=int, default=32)
    p.add_argument("--duration", type=int, default=60, help="seconds")
    p.add_argument("--duplicate-rate", type=float, default=0.1,
                   help="fraction of transfers sent twice with the same id")
    p.add_argument("--kill-node", help="compose service to stop, e.g. roach2")
    p.add_argument("--kill-at", type=int, default=20, help="seconds into the run")
    p.add_argument("--restart-at", type=int, help="seconds into the run to start it again")
    p.add_argument("--out", help="also save the results to this JSON file")
    args = p.parse_args()

    accounts = [a["id"] for a in requests.get(f"{args.url}/accounts?limit=1000").json()["accounts"]]
    before = requests.get(f"{args.url}/stats").json()
    print(f"{len(accounts)} accounts, total balance before: {before['total_balance']}")
    print(f"running {args.workers} workers for {args.duration}s ...")

    results, stop, t0 = Results(), threading.Event(), time.time()
    threads = [threading.Thread(target=worker, args=(args, accounts, results, stop, t0), daemon=True)
               for _ in range(args.workers)]
    for t in threads:
        t.start()

    killed = restarted = False
    while (elapsed := time.time() - t0) < args.duration:
        if args.kill_node and not killed and elapsed >= args.kill_at:
            compose("stop", args.kill_node)
            killed = True
        if args.kill_node and args.restart_at and killed and not restarted and elapsed >= args.restart_at:
            compose("start", args.kill_node)
            restarted = True
        time.sleep(0.2)
    stop.set()
    for t in threads:
        t.join()

    total = sum(results.status.values())
    after = requests.get(f"{args.url}/stats").json()

    print("\n=== timeline (requests per second: ok / failed) ===")
    for sec in sorted(results.per_second):
        c = results.per_second[sec]
        ok = c[200] + c[201]
        marks = ""
        if args.kill_node and sec == args.kill_at:
            marks = f"   <-- {args.kill_node} stopped"
        if args.restart_at and sec == args.restart_at:
            marks = f"   <-- {args.kill_node} started"
        print(f"t={sec:3d}s  {ok:5d} / {total_failed(c):3d}{marks}")

    print("\n=== summary ===")
    print(f"requests:        {total}  ({total / args.duration:.0f} req/s)")
    print(f"status codes:    {dict(results.status)}")
    print(f"latency ms:      p50={pct(results.latencies, .5):.0f} p95={pct(results.latencies, .95):.0f} "
          f"p99={pct(results.latencies, .99):.0f} mean={statistics.mean(results.latencies) * 1000:.0f}")
    print(f"replays:         {results.replays_ok}/{results.replays_sent} returned 200 (already applied)")
    print(f"served by node:  {dict(sorted(results.nodes.items()))}")
    print(f"leaseholders:    {dict(leaseholders())}  (ranges per node)")
    print(f"server retries:  {after['retries']}   (per API worker process)")
    print(f"total balance:   before={before['total_balance']} after={after['total_balance']}")
    print(f"unbalanced transfers in ledger: {after['unbalanced_transfers']}")
    ok = (Decimal(str(before["total_balance"])) == Decimal(str(after["total_balance"]))
          and after["unbalanced_transfers"] == 0)
    print("MONEY CONSERVED: " + ("YES" if ok else "NO  <-- BUG"))

    if args.out:
        lh = leaseholders()
        report = {
            "workers": args.workers, "duration": args.duration,
            "duplicate_rate": args.duplicate_rate, "kill_node": args.kill_node,
            "kill_at": args.kill_at if args.kill_node else None, "restart_at": args.restart_at,
            "requests": total, "status_codes": {str(k): v for k, v in results.status.items()},
            "latency_ms": {"p50": pct(results.latencies, .5), "p95": pct(results.latencies, .95),
                           "p99": pct(results.latencies, .99),
                           "mean": statistics.mean(results.latencies) * 1000},
            "replays_sent": results.replays_sent, "replays_ok": results.replays_ok,
            "served_by_node": {str(k): v for k, v in sorted(results.nodes.items())},
            "leaseholders": {str(k): v for k, v in lh},
            "server_retries": after["retries"],
            "total_balance_before": str(before["total_balance"]),
            "total_balance_after": str(after["total_balance"]),
            "unbalanced_transfers": after["unbalanced_transfers"],
            "money_conserved": ok,
            "timeline": [{"t": sec, "ok": c[200] + c[201], "rejected": c[422],
                          "failed": total_failed(c)}
                         for sec, c in sorted(results.per_second.items())],
        }
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2)
        print(f"saved results to {args.out}")


def total_failed(counter):
    return sum(v for k, v in counter.items() if k not in (200, 201, 422))


if __name__ == "__main__":
    main()
