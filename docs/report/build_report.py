"""
Builds docs/report/Distributed_Bank_Report.pdf.

    python docs/report/figures.py        # redraw figures from data/*.json
    python docs/report/build_report.py

Fill in TEAM and REPO_URL below before submitting.
"""
import json
import pathlib
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, KeepTogether, PageBreak,
                                Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

# ---- fill these in ----------------------------------------------------------
TEAM = [
    "Team member 1",
    "Team member 2",
    "Team member 3",
    "Team member 4",
]
REPO_URL = "https://github.com/<your-team>/<your-repo>"
# ------------------------------------------------------------------------------

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FIG = HERE / "figures"
OUT = HERE / "Distributed_Bank_Report.pdf"
steady = json.loads((HERE / "data" / "steady.json").read_text())
chaos = json.loads((HERE / "data" / "node_kill.json").read_text())

INK = colors.HexColor("#191919")
INK2 = colors.HexColor("#666666")
ACCENT = colors.HexColor("#1f5fae")
RULE = colors.HexColor("#d9d9d9")
HEAD_BG = colors.HexColor("#eef3fa")
CODE_BG = colors.HexColor("#f6f6f6")

ss = getSampleStyleSheet()
body = ParagraphStyle("body", parent=ss["BodyText"], fontName="Helvetica", fontSize=10,
                      leading=14.2, textColor=INK, spaceAfter=6)
small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=11, textColor=INK2)
cell = ParagraphStyle("cell", parent=body, fontSize=8.8, leading=11.2, spaceAfter=0)
cell_b = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold")
h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=15, leading=19,
                    textColor=ACCENT, spaceBefore=10, spaceAfter=8)
h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=11.5, leading=15,
                    textColor=INK, spaceBefore=8, spaceAfter=4)
caption = ParagraphStyle("cap", parent=small, alignment=TA_CENTER, spaceBefore=2, spaceAfter=10)
code = ParagraphStyle("code", fontName="Courier", fontSize=7.9, leading=9.8, textColor=INK)
code_small = ParagraphStyle("code_small", parent=code, fontSize=7.1, leading=8.9)

section_no = [0]


def H1(text):
    section_no[0] += 1
    return Paragraph(f"{section_no[0]}. {text}", h1)


def P(text):
    return Paragraph(text, body)


def C(text):
    return f'<font face="Courier">{escape(text)}</font>'


bullet_style = ParagraphStyle("bullet", parent=body, leftIndent=14, bulletIndent=3,
                              spaceAfter=4)


def bullets(items):
    return KeepTogether([Paragraph(i, bullet_style, bulletText="\u2022") for i in items]) \
        if len(items) <= 3 else [Paragraph(i, bullet_style, bulletText="\u2022") for i in items]


def code_block(text, style=None):
    t = Table([[Preformatted(text.strip("\n"), style or code)]], colWidths=[17 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CODE_BG),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 6),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return KeepTogether([t, Spacer(1, 8)])


def figure(name, width_cm, cap):
    img = Image(str(FIG / name))
    ratio = img.imageHeight / img.imageWidth
    img.drawWidth = width_cm * cm
    img.drawHeight = width_cm * cm * ratio
    return KeepTogether([img, Paragraph(cap, caption)])


def table(rows, widths, header=True):
    data = [[Paragraph(str(c), cell_b if (header and r == 0) else cell) for c in row]
            for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
             ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), HEAD_BG)]
    t.setStyle(TableStyle(style))
    return [t, Spacer(1, 8)]


def n(x):
    return f"{x:,}"


def money(x):
    return f"{float(x):,.2f}"


def stall_seconds(run):
    rows = {r["t"]: r["ok"] for r in run["timeline"]}
    secs = [t for t in range(run["kill_at"], run["restart_at"]) if rows.get(t, 0) == 0]
    return (min(secs), max(secs), len(secs)) if secs else (None, None, 0)


def on_page(canvas, doc):
    if doc.page == 1:
        return
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(INK2)
    canvas.drawString(2 * cm, 1.2 * cm, "Distributed Bank: CockroachDB transfer system")
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"{doc.page}")
    canvas.setStrokeColor(RULE)
    canvas.line(2 * cm, 1.55 * cm, A4[0] - 2 * cm, 1.55 * cm)
    canvas.restoreState()


def title_page():
    t = ParagraphStyle("t", parent=body, fontName="Helvetica-Bold", fontSize=24, leading=30,
                       textColor=INK, alignment=TA_CENTER)
    st = ParagraphStyle("st", parent=body, fontSize=13, leading=18, textColor=INK2,
                        alignment=TA_CENTER)
    ctr = ParagraphStyle("c", parent=body, alignment=TA_CENTER)
    return [
        Spacer(1, 4.5 * cm),
        Paragraph("Distributed Bank", t),
        Spacer(1, 6),
        Paragraph("A banking transfer system on a 3-node CockroachDB cluster", st),
        Spacer(1, 1.6 * cm),
        Paragraph("Distributed Database Systems: Final Project Report", ctr),
        Paragraph("Faculty of Computers and Data Sciences, Alexandria University", ctr),
        Paragraph("Fall 2026", ctr),
        Spacer(1, 0.8 * cm),
        Paragraph("Professor: Dr. Hatem<br/>TAs: Eng. Zeina Sherif, Aly Sewelam", ctr),
        Spacer(1, 1.2 * cm),
        Paragraph("<b>Team</b><br/>" + "<br/>".join(escape(m) for m in TEAM), ctr),
        Spacer(1, 1.2 * cm),
        Paragraph(f"Repository: {escape(REPO_URL)}", ctr),
        Paragraph(date.today().strftime("%d %B %Y"), ctr),
        PageBreak(),
    ]


def build():
    s0, s1, slen = stall_seconds(chaos)
    sc = steady["status_codes"]
    cc = chaos["status_codes"]
    chaos_failed = sum(r["failed"] for r in chaos["timeline"])
    steady_failed = sum(r["failed"] for r in steady["timeline"])
    chaos_rps = sum(r["ok"] for r in chaos["timeline"]) / chaos["duration"]
    steady_rps = sum(r["ok"] for r in steady["timeline"]) / steady["duration"]

    story = title_page()

    # 1 -------------------------------------------------------------------------
    story += [
        H1("Introduction"),
        P("We built a simple banking transfer system on CockroachDB v23.1. Customers own "
          "accounts, and money moves between accounts through transfers. The application is "
          "a REST API written in Python (FastAPI and psycopg 3). The database runs as a "
          "3-node cluster behind an HAProxy load balancer, all in Docker."),
        P("A bank is a demanding test for a distributed database. Two transfers that touch the "
          "same account must never interleave in a way that creates or destroys money. A "
          "client that resends a request after a timeout must not cause a second transfer. "
          "And the bank must keep running when a server dies. The project brief asks for "
          "exactly these properties:"),
        bullets([
            "a schema designed for a distributed database, running on at least 2 to 4 nodes;",
            "handling of failed transactions: <b>retry on serialization failure</b>, "
            "<b>idempotent sends</b> and <b>connection failover</b>;",
            "load tests showing that all nodes are used, plus stress tests: taking a node down "
            "while the app is running, and many concurrent insertions.",
        ]),
        P("This report follows the order in which we did the work: architecture, schema, "
          "application, failure handling, testing (including a bug the tests found), and load "
          "and failure testing. Our main check throughout is a simple invariant: "
          "<b>the total amount of money in the bank never changes</b>."),
    ]

    # 2 -------------------------------------------------------------------------
    story += [
        H1("System architecture"),
        figure("architecture.png", 14.5, "Figure 1. Deployment: API, load balancer and "
                                         "3-node CockroachDB cluster (docker-compose)."),
        P("We started from the course's template repository, which provides a docker-compose "
          "file for three CockroachDB v23.1.28 nodes and an HAProxy load balancer. Each "
          "component has a clear job:"),
        table([
            ["Component", "Role"],
            ["CockroachDB nodes (roach1 to roach3)",
             "Store the data. CockroachDB splits every table into <i>ranges</i> and keeps "
             "3 replicas of each range (one per node), kept consistent by the Raft consensus "
             "protocol. A write commits once a majority (2 of 3) of replicas accept it, so the "
             "cluster survives the loss of any one node."],
            ["HAProxy", "Single SQL entry point on port 26257. It spreads new connections "
             "round-robin over the nodes and polls each node's " + C("/health?ready=1") +
             " endpoint every 2 s. After 2 failed checks it stops routing to that node."],
            ["FastAPI application", "REST API with 4 worker processes. Each worker has a "
             "psycopg connection pool (up to 20 connections) pointed at HAProxy."],
            ["Load test client", "Python script with 32 threads that sends concurrent "
             "transfers and can stop a node mid-run with " + C("docker compose stop") + "."],
        ], [4.2, 12.3]),
        P("Every node can accept any query. The node a client is connected to (the "
          "<i>gateway</i>) forwards each read or write to the <i>leaseholder</i> of the range "
          "involved: the replica that coordinates that range. Spreading both connections "
          "(through HAProxy) and leaseholders (through the schema design below) over the "
          "nodes is what makes all three nodes do useful work."),
    ]

    # 3 -------------------------------------------------------------------------
    story += [
        H1("Database schema"),
        P("The schema has four tables. A customer owns accounts. A transfer moves an amount "
          "from one account to another and is recorded as two ledger entries: a debit and a "
          "credit (double-entry bookkeeping)."),
        figure("erd.png", 14.5, "Figure 2. Entity-relationship diagram."),
        table([
            ["Table", "Purpose and key constraints"],
            ["customers", "Account holders. " + C("email") + " is UNIQUE, which also makes "
             "customer creation idempotent."],
            ["accounts", "One row per account. " + C("balance DECIMAL(15,2) CHECK (balance >= 0)") +
             ": no overdrafts. Indexed by " + C("customer_id") + "."],
            ["transfers", "One row per transfer. The primary key " + C("id") + " is chosen by "
             "the client and is the idempotency key. " + C("CHECK (amount > 0)") + " and " +
             C("CHECK (from_account_id <> to_account_id)") + ". Indexed by sender and by "
             "receiver, newest first, for account history."],
            ["ledger_entries", "Append-only audit trail: one negative (debit) and one positive "
             "(credit) row per transfer. " + C("UNIQUE (transfer_id, account_id)") + "."],
        ], [3.2, 13.3]),
        Paragraph("Design choices for a distributed database", h2),
        bullets([
            "<b>Random UUID primary keys, not SERIAL.</b> CockroachDB stores rows sorted by "
            "primary key. Sequential keys would put every new row at the end of the last range, "
            "so a single leaseholder (one node) would take every insert: a hotspot. "
            + C("gen_random_uuid()") + " and client-generated UUIDs spread inserts evenly over "
            "the keyspace and therefore over the nodes.",
            "<b>Pre-split and scattered ranges.</b> A new table starts as one range with one "
            "leaseholder. The schema splits each table into 4 ranges at UUID boundaries "
            "(0x40..., 0x80..., 0xc0...) and runs " + C("ALTER TABLE ... SCATTER") + " so "
            "the leaseholders are spread over all nodes from the first request, instead of "
            "waiting for the data to grow large enough to split on its own.",
            "<b>Exact money type.</b> Amounts are " + C("DECIMAL(15,2)") + ", never floating "
            "point, and the constraints are enforced by the database, not only by the app.",
            "<b>Auditable by construction.</b> Each transfer's ledger entries must sum to zero, "
            "and the sum of all balances must stay constant. The " + C("/stats") + " endpoint "
            "checks both after every load test.",
        ]),
        P("The full DDL is in Appendix A and in " + C("db/schema.sql") + ". " +
          C("db/seed.sql") + " creates 50 customers with 2 accounts each, holding 10,000.00 EGP "
          "per account: 1,000,000.00 EGP in total."),
    ]

    # 4 -------------------------------------------------------------------------
    story += [
        H1("Application"),
        P("The code is split into three modules: " + C("db.py") + " (connection pool and "
          "retry loop), " + C("bank.py") + " (banking operations, each one a function that "
          "runs inside a transaction) and " + C("api.py") + " (HTTP endpoints). Every "
          "response includes the id of the CockroachDB node that served it, which is how the "
          "load test measures how the work is spread."),
        table([
            ["Endpoint", "Behaviour"],
            ["POST /customers", "Create a customer; idempotent on email."],
            ["POST /accounts", "Open an account with an optional client-chosen id; idempotent on id."],
            ["GET /accounts/{id}", "Balance of one account; " + C("/ledger") + " gives its history."],
            ["POST /transfers", "Move money. Returns <b>201</b> when applied, <b>200</b> when the "
             "same id was already applied, <b>404</b> for an unknown account, <b>409</b> if the id "
             "was used for a different transfer, <b>422</b> for insufficient funds or invalid input."],
            ["GET /transfers/{id}", "Look up a transfer, e.g. after a timeout."],
            ["GET /stats", "Total balance, counts, unbalanced transfers, retry counters."],
        ], [4.2, 12.3]),
        Paragraph("The transfer transaction", h2),
        KeepTogether([P("A transfer is a single serializable transaction with four steps:"),
        code_block("""
-- 0. lock both accounts, always in id order (prevents conflict storms, see section 6)
SELECT id FROM accounts WHERE id IN ($from, $to) ORDER BY id FOR UPDATE;
-- 1. claim the idempotency key; no row back = this transfer was already done
INSERT INTO transfers (id, from_account_id, to_account_id, amount)
VALUES ($id, $from, $to, $amount) ON CONFLICT (id) DO NOTHING RETURNING id;
-- 2. debit only if the money is there (check and update are one atomic statement)
UPDATE accounts SET balance = balance - $amount
 WHERE id = $from AND balance >= $amount RETURNING balance;
UPDATE accounts SET balance = balance + $amount WHERE id = $to;
-- 3. double-entry ledger
INSERT INTO ledger_entries (transfer_id, account_id, amount)
VALUES ($id, $from, -$amount), ($id, $to, $amount);
""")]),
        P("If the debit matches no row, the account lacks funds. The function raises an "
          "error, and the whole transaction rolls back, including the claimed transfer row. "
          "The same id can therefore be used again once the account has been topped up; our "
          "tests check this."),
    ]

    # 5 -------------------------------------------------------------------------
    story += [
        H1("Handling failed transactions"),
        Paragraph("5.1 Retry on failed serialization", h2),
        P("CockroachDB runs every transaction at SERIALIZABLE isolation. When two concurrent "
          "transactions conflict, it aborts one with SQLSTATE <b>40001</b> "
          "(" + C("SerializationFailure") + ", e.g. " + C("ReadWithinUncertaintyIntervalError") +
          " or " + C("TransactionAbortedError") + ") and expects the client to run it again. "
          "All database work in the application goes through one function:"),
        code_block("""
RETRYABLE = (errors.SerializationFailure,        # 40001: conflict, run again
             errors.StatementCompletionUnknown,  # 40003: commit outcome unknown
             psycopg.OperationalError,           # connection lost (node died)
             psycopg.InterfaceError)

def run_transaction(fn, max_retries=10, base_delay=0.05, max_delay=2.0):
    attempt = 0
    while True:
        try:
            with pool.connection() as conn:
                with conn.transaction():
                    return fn(conn)
        except RETRYABLE as e:
            attempt += 1
            if attempt > max_retries:
                raise
            delay = min(max_delay, base_delay * 2 ** attempt)
            time.sleep(random.uniform(0, delay))     # exponential backoff, full jitter
"""),
        P("Each attempt is a fresh transaction on a fresh connection from the pool, and nothing "
          "from a failed attempt is kept. The random (jittered) delay keeps transactions that "
          "collided from colliding again on the next attempt. Business errors (insufficient "
          "funds, unknown account) are not retried."),
        Paragraph("5.2 Idempotent sends", h2),
        P("Retrying is only safe if running a transfer twice has the same effect as running it "
          "once. The dangerous case is the <b>ambiguous commit</b>: the commit reaches the "
          "database and succeeds, but the connection dies before the acknowledgement arrives "
          "(SQLSTATE 40003, or a dropped connection). The client cannot tell whether the "
          "transfer happened."),
        P("Our solution: <b>the client generates the transfer id</b> (a UUID) and the id is the "
          "table's primary key. Step 1 of the transfer inserts it with " +
          C("ON CONFLICT (id) DO NOTHING") + ". If the earlier attempt committed, the row "
          "exists, the insert returns nothing, and the function returns the existing transfer "
          "with " + C("replayed: true") + " (HTTP 200) without touching any balance. If a "
          "concurrent request with the same id is still in flight, CockroachDB makes the second "
          "one wait for the first and then sees the row. A request that reuses an id with "
          "different details is rejected with 409, so a client bug cannot silently turn one "
          "transfer into another."),
        P("The same idea protects the outer layer. A client that times out on the HTTP request "
          "can simply resend the same body. The load test does this on purpose for "
          f"{int(steady['duplicate_rate'] * 100)}% of all transfers."),
        Paragraph("5.3 Connection failover", h2),
        bullets([
            "<b>HAProxy health checks.</b> Each node's readiness endpoint is polled every 2 s; "
            "after 2 failures the node is taken out of rotation, and it is put back after 2 "
            "successes.",
            "<b>Pool hygiene.</b> The psycopg pool checks each connection before handing it out "
            "and recycles connections after 60 s, so connections to a dead node are discarded and "
            "connections slowly rebalance onto a node that has come back.",
            "<b>Retry on connection errors.</b> A transaction cut off by a dying node raises "
            + C("OperationalError") + " and is rerun on a new connection, which HAProxy routes "
            "to a live node. This is safe because of 5.2.",
            "<b>Fallback hosts.</b> The connection string lists HAProxy first and then the three "
            "nodes' direct ports: " + C("host=localhost:26257,localhost:26258,...") + ". "
            "If HAProxy itself is down, libpq tries the nodes in turn.",
        ]),
    ]

    # 6 -------------------------------------------------------------------------
    story += [
        H1("Testing and what it found"),
        P("We wrote integration tests (" + C("tests/test_bank.py") + ", pytest) that run the "
          "API in-process against the real cluster. All 8 pass:"),
        table([
            ["Test", "What it proves"],
            ["transfer moves money, balanced ledger", "Balances change by the amount; ledger gets a matching debit."],
            ["resending same id moves money once", "Second send returns 200 replayed; balance debited once."],
            ["reused id for a different transfer", "Returns 409; nothing changes."],
            ["insufficient funds", "Returns 422; nothing recorded; the same id succeeds after a top-up."],
            ["unknown account / self-transfer / negative amount", "404 / 422 / 422."],
            ["40 concurrent transfers in both directions", "All succeed despite conflicts; both balances end where expected."],
            ["same transfer sent 10 times concurrently", "Exactly one 201 and nine 200s; money moved once."],
            ["stats after all tests", "No transfer has unbalanced ledger entries."],
        ], [6.2, 10.3]),
        Paragraph("A bug the concurrency test found", h2),
        P("The first version of the transfer function did not lock the accounts up front; it "
          "went straight to the UPDATE statements. The test that sends 40 transfers between the "
          "<i>same two accounts</i> in both directions, 16 at a time, failed: some transfers "
          "gave up after all 10 retries."),
        P("The log showed why. A transfer from A to B touches A first, and a transfer from B "
          "to A touches B first. Under heavy contention they kept aborting each other "
          "(" + C("TransactionAbortedError(ABORT_REASON_PUSHER_ABORTED)") + ", "
          + C("ReadWithinUncertaintyIntervalError") + "). Each retry joined the same pile-up, "
          "and in one run attempts reached 10/10 six times."),
        P("The fix is the classic lock-ordering rule: the transfer first runs "
          + C("SELECT ... FOR UPDATE") + " on both account rows, <b>sorted by id</b>. Every "
          "transfer between the same two accounts now takes the locks in the same order, so "
          "a conflicting transfer waits in line instead of aborting. After the change the "
          "suite passed on every run, and retries became rare: "
          f"{steady['server_retries']['retries']} retries in the 60-second steady load test "
          "(counted in one of the 4 API worker processes). Retries remain the safety net, but "
          "they should handle rare conflicts, not a design that causes them."),
    ]

    # 7 -------------------------------------------------------------------------
    story += [
        H1("Load and failure testing"),
        P("The load test (" + C("loadtest/loadtest.py") + ") starts 32 threads. Each picks two "
          "random accounts out of 100 and sends a transfer of 0.01 to 50.00 EGP with a new "
          "UUID. 10% of transfers are sent a second time with the same id, like a client "
          "retrying after a timeout. At the end the script compares the total balance before and "
          "after, checks the ledger, and reads " + C("SHOW RANGES ... WITH DETAILS") + " to "
          "see where the leaseholders are. Everything ran on one laptop (Docker Desktop on "
          "Windows), so absolute throughput is modest; the point is behaviour, not speed."),
        Paragraph("7.1 Steady load: are all nodes used?", h2),
        table([
            ["Metric", f"Steady load, {steady['duration']} s, {steady['workers']} clients"],
            ["Requests", f"{n(steady['requests'])}  ({n(int(sc.get('201', 0)))} applied, "
                         f"{n(int(sc.get('200', 0)))} replays, {n(steady_failed)} failed)"],
            ["Throughput", f"{steady_rps:.0f} successful requests/s"],
            ["Latency p50 / p95 / p99", f"{steady['latency_ms']['p50']:.0f} / "
             f"{steady['latency_ms']['p95']:.0f} / {steady['latency_ms']['p99']:.0f} ms"],
            ["Requests served by node 1 / 2 / 3", " / ".join(
                n(steady["served_by_node"].get(k, 0)) for k in "123")],
            ["Range leaseholders on node 1 / 2 / 3", " / ".join(
                str(steady["leaseholders"].get(k, 0)) for k in "123")],
            ["Replays answered 200 (already applied)",
             f"{steady['replays_ok']} / {steady['replays_sent']}"],
            ["Total balance before / after", f"{money(steady['total_balance_before'])} / "
                                             f"{money(steady['total_balance_after'])}"],
        ], [6.5, 10.0]),
        figure("per_node.png", 15.5, "Figure 3. Requests served by each CockroachDB node "
                                     "(the gateway the request's connection went to)."),
        P("In the steady run, requests are split almost evenly over the three nodes (left of "
          "Figure 3), and every node holds range leases, so every node coordinates part of the "
          "writes. The leaseholder counts are not perfectly balanced: CockroachDB moves leases "
          "over time based on load, and with only 16 small ranges a difference of a few ranges "
          "is normal. Latency has a long tail (p95 above 1 s) because 32 clients compete for "
          "only 100 accounts: transfers that share an account queue on its row lock."),
        Paragraph("7.2 Stress test: taking a node down", h2),
        P(f"In the second run, <b>roach2 was stopped {chaos['kill_at']} s into a "
          f"{chaos['duration']} s run and started again at {chaos['restart_at']} s</b>, while "
          f"the 32 clients kept sending transfers."),
        figure("timeline.png", 15.5, "Figure 4. Successful transfers per second. The shaded "
                                     "band is the time roach2 was down."),
        table([
            ["Metric", f"roach2 down from {chaos['kill_at']} s to {chaos['restart_at']} s"],
            ["Requests", f"{n(chaos['requests'])}  ({n(int(cc.get('201', 0)))} applied, "
                         f"{n(int(cc.get('200', 0)))} replays)"],
            ["<b>Failed requests</b>", f"<b>{chaos_failed}</b>"],
            ["Throughput (whole run)", f"{chaos_rps:.0f} successful requests/s"],
            ["Pause after the node stopped",
             f"{slen} s with no completed transfers (t = {s0} to {s1} s)" if slen else "none"],
            ["Requests served by node 1 / 2 / 3", " / ".join(
                n(chaos["served_by_node"].get(k, 0)) for k in "123")],
            ["Replays answered 200", f"{chaos['replays_ok']} / {chaos['replays_sent']}"],
            ["Total balance before / after", f"{money(chaos['total_balance_before'])} / "
                                             f"{money(chaos['total_balance_after'])}"],
            ["Unbalanced transfers in ledger", str(chaos["unbalanced_transfers"])],
        ], [6.5, 10.0]),
        P(f"<b>No request failed.</b> For about {slen} seconds after roach2 stopped, no transfer "
          "completed. During that window the ranges whose leaseholder was on roach2 cannot "
          "accept writes until their leases expire and a replica on roach1 or roach3 takes over. "
          "Requests in that window were delayed, not lost: they completed once the new "
          "leaseholders were in place, and the clients never saw an error. After that the "
          "cluster kept serving transfers on two nodes with full throughput (Figure 4)."),
        P("When roach2 came back it rejoined the cluster and caught up on the writes it had "
          "missed through Raft. It received few requests ("
          f"{n(chaos['served_by_node'].get('2', 0))} in total, Figure 3 right) because "
          "the pools keep their existing connections to roach1 and roach3 until those connections "
          "reach their 60 s lifetime; HAProxy only balances <i>new</i> connections. Over a "
          "longer run the load evens out again, as the steady-state test shows."),
        P("We did not investigate why throughput in the first 20 seconds of this run was lower "
          "and noisier than in the steady run. It started before any node was stopped, so it "
          "does not affect the failover result."),
        P("In both runs the total balance was exactly 1,000,000.00 EGP before and after, and no "
          "transfer had unbalanced ledger entries. In an earlier node-kill run, the API also "
          "logged 5 ambiguous commits (" + C("StatementCompletionUnknown") + ") and 2 dropped "
          "connections (" + C("AdminShutdown") + ") at the moment the node stopped. All were "
          "retried, and the money check still passed: idempotency did its job."),
        Paragraph("7.3 Concurrent insertions", h2),
        P("The brief asks to try many insertions at the same time. Every transfer inserts "
          "three rows (one transfer and two ledger entries), so the steady run alone performed "
          f"about {n(int(sc.get('201', 0)) * 3)} concurrent inserts from 32 clients. The "
          "integration tests add the sharper cases: 40 conflicting transfers on the same two "
          "accounts, and the same transfer inserted 10 times at once, of which exactly one "
          "is applied."),
    ]

    # 8 -------------------------------------------------------------------------
    story += [
        H1("Conclusions and lessons learned"),
        bullets([
            "<b>Serializable isolation pushes the work to the client.</b> CockroachDB guarantees "
            "correctness by aborting transactions, so a retry loop is mandatory, not optional.",
            "<b>Retries are only safe with idempotency.</b> Without client-generated transfer ids, "
            "every ambiguous commit during a node failure could have doubled a transfer.",
            "<b>Retries do not fix contention.</b> Our concurrency test showed that a design with "
            "inconsistent lock ordering can exhaust any retry budget. Locking rows in a fixed "
            "order removed the problem at its source.",
            "<b>Key choice decides the load distribution.</b> Random UUID keys plus pre-split, "
            "scattered ranges put leaseholders on every node; sequential keys would have "
            "concentrated writes on one node.",
            "<b>Failover is a pause, not an outage.</b> Losing a node caused a pause of a few "
            "seconds while leases moved, with zero failed requests and no lost or duplicated money.",
        ]),
        Paragraph("Possible improvements", h2),
        bullets([
            "Retry 40001 inside the transaction using CockroachDB's " + C("SAVEPOINT cockroach_restart") +
            " protocol, which keeps the transaction's priority across attempts and reduces "
            "starvation under heavy contention.",
            "Run the API itself as several containers behind the load balancer, so the app tier "
            "has no single point of failure either.",
            "A 5-node cluster with replication factor 5 would survive two simultaneous node failures.",
        ]),
    ]

    # 9 -------------------------------------------------------------------------
    story += [
        H1("How to run"),
        code_block("""
docker compose up -d                      # 3 CockroachDB nodes + HAProxy
python -m venv .venv && .venv/Scripts/activate
pip install -r app/requirements.txt
python scripts/init_db.py                 # schema + seed data (--reset to start over)
cd app && uvicorn api:app --port 8000 --workers 4

pytest -v tests                           # integration tests
python loadtest/loadtest.py --workers 32 --duration 60
python loadtest/loadtest.py --duration 90 --kill-node roach2 --kill-at 20 --restart-at 55
"""),
        P("CockroachDB admin UI: http://localhost:8080. HAProxy statistics: "
          "http://localhost:8404. API documentation (Swagger): http://localhost:8000/docs."),
    ]

    # Appendix --------------------------------------------------------------------
    schema = (ROOT / "db" / "schema.sql").read_text()
    ddl = schema[schema.index("CREATE DATABASE"):schema.index("-- Pre-split")].strip()
    story += [
        PageBreak(),
        Paragraph("Appendix A. Schema DDL", h1),
        code_block(ddl, code_small),
        P("The schema then pre-splits each table at UUIDs 0x40..., 0x80... and 0xc0... with "
          + C("ALTER TABLE ... SPLIT AT VALUES (...)") + " and runs "
          + C("ALTER TABLE ... SCATTER") + " (see " + C("db/schema.sql") + ")."),
    ]

    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2.2 * cm,
                            title="Distributed Bank: Final Project Report",
                            author=", ".join(TEAM), subject="Distributed Database Systems")
    flat = []
    for item in story:
        flat.extend(item if isinstance(item, list) else [item])
    doc.build(flat, onFirstPage=on_page, onLaterPages=on_page)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    build()
