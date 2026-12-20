"""
Integration tests: they run the API in-process against the real cluster.
Start the cluster and run scripts/init_db.py first.

    pytest -v tests
"""
import sys
import pathlib
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))
import api  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(api.app) as c:
        yield c


def new_account(client, balance="1000.00"):
    email = f"test-{uuid.uuid4()}@bank.example"
    customer = client.post("/customers", json={"full_name": "Test", "email": email}).json()
    r = client.post("/accounts", json={"customer_id": customer["id"], "initial_balance": balance})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def balance(client, account_id):
    return Decimal(client.get(f"/accounts/{account_id}").json()["balance"])


def send(client, tid, a, b, amount):
    return client.post("/transfers", json={
        "id": str(tid), "from_account_id": a, "to_account_id": b, "amount": amount})


def test_transfer_moves_money_and_writes_balanced_ledger(client):
    a, b = new_account(client), new_account(client)
    r = send(client, uuid.uuid4(), a, b, "250.50")
    assert r.status_code == 201
    assert r.json()["replayed"] is False
    assert balance(client, a) == Decimal("749.50")
    assert balance(client, b) == Decimal("1250.50")
    entries = client.get(f"/accounts/{a}/ledger").json()["entries"]
    assert [Decimal(e["amount"]) for e in entries] == [Decimal("-250.50")]


def test_resending_same_transfer_id_moves_money_once(client):
    a, b = new_account(client), new_account(client)
    tid = uuid.uuid4()
    first = send(client, tid, a, b, "100.00")
    second = send(client, tid, a, b, "100.00")
    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json()["replayed"] is True
    assert balance(client, a) == Decimal("900.00")


def test_reusing_transfer_id_for_different_transfer_is_rejected(client):
    a, b = new_account(client), new_account(client)
    tid = uuid.uuid4()
    assert send(client, tid, a, b, "10.00").status_code == 201
    assert send(client, tid, a, b, "99.00").status_code == 409
    assert balance(client, a) == Decimal("990.00")


def test_insufficient_funds_changes_nothing_and_id_stays_usable(client):
    a, b = new_account(client, "50.00"), new_account(client)
    tid = uuid.uuid4()
    assert send(client, tid, a, b, "80.00").status_code == 422
    assert balance(client, a) == Decimal("50.00")
    assert client.get(f"/transfers/{tid}").status_code == 404
    # top the account up, then the same id goes through
    assert send(client, uuid.uuid4(), b, a, "30.00").status_code == 201
    assert send(client, tid, a, b, "80.00").status_code == 201
    assert balance(client, a) == Decimal("0.00")


def test_unknown_account_and_self_transfer_are_rejected(client):
    a = new_account(client)
    assert send(client, uuid.uuid4(), a, str(uuid.uuid4()), "1.00").status_code == 404
    assert send(client, uuid.uuid4(), a, a, "1.00").status_code == 422
    assert send(client, uuid.uuid4(), a, str(uuid.uuid4()), "-5").status_code == 422


def test_concurrent_transfers_in_both_directions_conserve_money(client):
    # Opposite-direction transfers on the same two rows force serialization
    # conflicts; run_transaction must retry them until every one succeeds.
    a, b = new_account(client), new_account(client)
    jobs = [(a, b) if i % 2 else (b, a) for i in range(40)]
    with ThreadPoolExecutor(max_workers=16) as pool:
        codes = list(pool.map(lambda p: send(client, uuid.uuid4(), p[0], p[1], "5.00").status_code, jobs))
    assert codes == [201] * 40
    assert balance(client, a) + balance(client, b) == Decimal("2000.00")
    assert balance(client, a) == Decimal("1000.00")  # 20 each way


def test_same_transfer_sent_concurrently_is_applied_once(client):
    a, b = new_account(client), new_account(client)
    tid = uuid.uuid4()
    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = sorted(pool.map(lambda _: send(client, tid, a, b, "7.00").status_code, range(10)))
    assert codes == [200] * 9 + [201]
    assert balance(client, a) == Decimal("993.00")


def test_stats_show_no_unbalanced_transfers(client):
    s = client.get("/stats").json()
    assert s["unbalanced_transfers"] == 0
