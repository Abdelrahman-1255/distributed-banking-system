"""
Database access helpers for the banking transfer system.

  - A connection pool that points at HAProxy, which load-balances across the
    CockroachDB nodes and stops sending traffic to a node that fails its
    health check.
  - Fallback hosts in the connection string: if HAProxy itself is down,
    libpq tries the nodes directly, one after another.
  - run_transaction(): retries on serialization conflicts (SQLSTATE 40001),
    ambiguous commits (40003) and dropped connections.

Retrying is only safe because every write is idempotent: a transfer's
primary key is a UUID chosen by the client, and the INSERT uses
ON CONFLICT DO NOTHING. If a commit succeeded but the connection died before
we heard back, the retry finds the existing transfer instead of moving the
money a second time (see transfers.py).
"""
import logging
import os
import random
import threading
import time

import psycopg
from psycopg import errors
from psycopg_pool import ConnectionPool

log = logging.getLogger("bank.db")

DSN = os.getenv(
    "DATABASE_URL",
    # First host is HAProxy; the others are the nodes' direct ports, used only
    # if HAProxy cannot be reached.
    "postgresql://root@localhost:26257,localhost:26258,localhost:26259,localhost:26260"
    "/bank?sslmode=disable&connect_timeout=3&application_name=bank-api",
)

# Short max_lifetime and a health check make the pool drop connections to a
# node that has died instead of handing them to our code.
pool = ConnectionPool(
    DSN,
    min_size=2,
    max_size=int(os.getenv("POOL_MAX_SIZE", "20")),
    max_lifetime=60,
    check=ConnectionPool.check_connection,
    open=False,
)


def open_pool():
    pool.open(wait=True, timeout=30)


def close_pool():
    pool.close()


# 40001 SerializationFailure: CockroachDB aborted us to keep transactions
#   serializable; running the transaction again is the documented fix.
# 40003 StatementCompletionUnknown: the commit's outcome is ambiguous (e.g. a
#   node died while committing). Safe to retry only because writes are idempotent.
# OperationalError / InterfaceError: the connection broke (node or HAProxy went
#   away). The pool will hand us a connection to a healthy node next time.
RETRYABLE = (
    errors.SerializationFailure,
    errors.StatementCompletionUnknown,
    psycopg.OperationalError,
    psycopg.InterfaceError,
)

_stats_lock = threading.Lock()
retry_stats = {"retries": 0, "by_error": {}}


def _count_retry(exc):
    name = type(exc).__name__
    with _stats_lock:
        retry_stats["retries"] += 1
        retry_stats["by_error"][name] = retry_stats["by_error"].get(name, 0) + 1


def run_transaction(fn, max_retries=10, base_delay=0.05, max_delay=2.0):
    """
    Run fn(conn) inside a transaction, retrying on retryable errors.

    fn must be safe to run more than once: it gets a fresh transaction each
    attempt, and nothing from a failed attempt is kept.
    """
    attempt = 0
    while True:
        try:
            with pool.connection() as conn:
                with conn.transaction():
                    return fn(conn)
        except RETRYABLE as e:
            attempt += 1
            _count_retry(e)
            if attempt > max_retries:
                raise
            # Exponential backoff with full jitter, so clients that collided
            # do not collide again on the next attempt.
            delay = min(max_delay, base_delay * (2 ** attempt))
            log.warning("retry %d/%d after %s: %s", attempt, max_retries,
                        type(e).__name__, str(e).splitlines()[0] if str(e) else "")
            time.sleep(random.uniform(0, delay))
        # Any other exception (constraint violation, bad SQL, business rule)
        # is not transient: let it propagate.


if __name__ == "__main__":
    open_pool()
    print(run_transaction(lambda c: c.execute("SELECT version()").fetchone()))
    close_pool()
