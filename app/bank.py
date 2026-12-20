"""
Banking operations. Every function takes an open connection inside a
transaction and is safe to run more than once (run_transaction may retry it).
"""
from decimal import Decimal
from uuid import UUID

from psycopg.rows import dict_row


class BankError(Exception):
    """A business-rule failure: not transient, never retried."""


class NotFound(BankError):
    pass


class InsufficientFunds(BankError):
    pass


class IdempotencyConflict(BankError):
    """The same transfer id was reused with different details."""


def gateway_node(conn) -> int:
    """The CockroachDB node this connection is talking to (via HAProxy)."""
    return conn.execute("SELECT crdb_internal.node_id()").fetchone()[0]


# --- customers ---------------------------------------------------------------

def create_customer(conn, full_name: str, email: str) -> dict:
    # email is UNIQUE, so it is the natural idempotency key for customers.
    cur = conn.cursor(row_factory=dict_row)
    cur.execute(
        """INSERT INTO customers (full_name, email) VALUES (%s, %s)
           ON CONFLICT (email) DO NOTHING""",
        (full_name, email),
    )
    return cur.execute(
        "SELECT id, full_name, email, created_at FROM customers WHERE email = %s",
        (email,),
    ).fetchone()


# --- accounts ----------------------------------------------------------------

def create_account(conn, account_id: UUID, customer_id: UUID,
                   initial_balance: Decimal, currency: str = "EGP") -> dict:
    # account_id comes from the client, so a retried request does not open a
    # second account.
    cur = conn.cursor(row_factory=dict_row)
    cur.execute(
        """INSERT INTO accounts (id, customer_id, currency, balance)
           VALUES (%s, %s, %s, %s) ON CONFLICT (id) DO NOTHING""",
        (account_id, customer_id, currency, initial_balance),
    )
    return get_account(conn, account_id)


def get_account(conn, account_id: UUID) -> dict:
    row = conn.cursor(row_factory=dict_row).execute(
        """SELECT id, customer_id, currency, balance, created_at
           FROM accounts WHERE id = %s""",
        (account_id,),
    ).fetchone()
    if row is None:
        raise NotFound(f"account {account_id} not found")
    return row


def list_accounts(conn, limit: int = 100) -> list[dict]:
    return conn.cursor(row_factory=dict_row).execute(
        """SELECT id, customer_id, currency, balance, created_at
           FROM accounts ORDER BY id LIMIT %s""",
        (limit,),
    ).fetchall()


def account_ledger(conn, account_id: UUID, limit: int = 50) -> list[dict]:
    get_account(conn, account_id)
    return conn.cursor(row_factory=dict_row).execute(
        """SELECT transfer_id, amount, created_at FROM ledger_entries
           WHERE account_id = %s ORDER BY created_at DESC LIMIT %s""",
        (account_id, limit),
    ).fetchall()


# --- transfers ---------------------------------------------------------------

def get_transfer(conn, transfer_id: UUID) -> dict:
    row = conn.cursor(row_factory=dict_row).execute(
        """SELECT id, from_account_id, to_account_id, amount, created_at
           FROM transfers WHERE id = %s""",
        (transfer_id,),
    ).fetchone()
    if row is None:
        raise NotFound(f"transfer {transfer_id} not found")
    return row


def transfer(conn, transfer_id: UUID, from_id: UUID, to_id: UUID,
             amount: Decimal) -> dict:
    """
    Move `amount` from one account to another, exactly once per transfer_id.

    Returns {"transfer": ..., "replayed": bool}. replayed=True means this id
    was already processed (by an earlier request or an earlier attempt whose
    commit we never heard about), so nothing was changed this time.
    """
    # Step 0: lock both account rows up front, always in the same (id) order.
    # Without this, A->B and B->A transfers lock the rows in opposite orders,
    # abort each other and burn through retries under contention. With it,
    # conflicting transfers queue on the lock instead of aborting.
    locked = conn.execute(
        "SELECT id FROM accounts WHERE id IN (%s, %s) ORDER BY id FOR UPDATE",
        (from_id, to_id),
    ).fetchall()
    found = {row[0] for row in locked}
    for acc in (from_id, to_id):
        if acc not in found:
            raise NotFound(f"account {acc} not found")

    # Step 1: claim the idempotency key. If the row already exists, a
    # concurrent or earlier request with this id has (or will have) done the
    # work; CockroachDB makes us wait for it, then DO NOTHING.
    claimed = conn.execute(
        """INSERT INTO transfers (id, from_account_id, to_account_id, amount)
           VALUES (%s, %s, %s, %s)
           ON CONFLICT (id) DO NOTHING RETURNING id""",
        (transfer_id, from_id, to_id, amount),
    ).fetchone()

    if claimed is None:
        existing = get_transfer(conn, transfer_id)
        if (existing["from_account_id"], existing["to_account_id"],
                existing["amount"]) != (from_id, to_id, amount):
            raise IdempotencyConflict(
                f"transfer id {transfer_id} was already used for a different transfer")
        return {"transfer": existing, "replayed": True}

    # Step 2: debit, only if the money is there. Doing the check in the
    # UPDATE's WHERE clause (not a separate SELECT) keeps it atomic.
    debited = conn.execute(
        """UPDATE accounts SET balance = balance - %s
           WHERE id = %s AND balance >= %s RETURNING balance""",
        (amount, from_id, amount),
    ).fetchone()
    if debited is None:
        # Raising rolls back the whole transaction, including the claimed
        # transfer row, so the same id can be retried once funds arrive.
        raise InsufficientFunds(f"account {from_id} has insufficient funds")

    conn.execute(
        "UPDATE accounts SET balance = balance + %s WHERE id = %s",
        (amount, to_id),
    )

    # Step 3: double-entry ledger.
    conn.execute(
        """INSERT INTO ledger_entries (transfer_id, account_id, amount)
           VALUES (%s, %s, %s), (%s, %s, %s)""",
        (transfer_id, from_id, -amount, transfer_id, to_id, amount),
    )

    return {"transfer": get_transfer(conn, transfer_id), "replayed": False}


# --- audit -------------------------------------------------------------------

def totals(conn) -> dict:
    row = conn.cursor(row_factory=dict_row).execute(
        """SELECT (SELECT coalesce(sum(balance), 0) FROM accounts) AS total_balance,
                  (SELECT count(*) FROM accounts) AS accounts,
                  (SELECT count(*) FROM transfers) AS transfers,
                  (SELECT count(*) FROM (
                       SELECT transfer_id FROM ledger_entries
                       GROUP BY transfer_id HAVING sum(amount) <> 0)) AS unbalanced_transfers"""
    ).fetchone()
    return row
