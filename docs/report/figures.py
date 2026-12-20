"""Draws the report's figures into docs/report/figures/ from the saved load-test data."""
import json
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "figures"
DATA = HERE / "data"

INK = "#191919"
INK2 = "#666666"
GRID = "#e6e6e6"
BLUE = "#257de0"      # categorical slot 1
ORANGE = "#f47230"    # categorical slot 2
NEUTRAL_FILL = "#f2f2f2"
DOWN_BAND = "#e9e9e9"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "text.color": INK,
    "axes.edgecolor": INK2, "axes.labelcolor": INK2, "xtick.color": INK2,
    "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
})


def box(ax, x, y, w, h, title, lines=(), fill="white", edge=INK2, title_fill=None):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.08",
                                fc=fill, ec=edge, lw=1.2))
    if title_fill:
        ax.add_patch(FancyBboxPatch((x, y + h - 0.42), w, 0.42,
                                    boxstyle="round,pad=0,rounding_size=0.08",
                                    fc=title_fill, ec=edge, lw=1.2))
    ax.text(x + w / 2, y + h - 0.21, title, ha="center", va="center",
            fontsize=9.5, fontweight="bold", color="white" if title_fill else INK)
    for i, line in enumerate(lines):
        ax.text(x + 0.12, y + h - 0.68 - i * 0.30, line, ha="left", va="center",
                fontsize=7.2, family="DejaVu Sans Mono", color=INK)


def arrow(ax, x1, y1, x2, y2, label=None, both=False, label_dx=0.08):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="<|-|>" if both else "-|>", color=INK2, lw=1.1))
    if label:
        ax.text((x1 + x2) / 2 + label_dx, (y1 + y2) / 2, label, fontsize=7.5, color=INK2,
                va="center")


def architecture():
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    ax.set_xlim(0, 12); ax.set_ylim(0, 6.8); ax.axis("off")
    box(ax, 3.8, 5.75, 4.4, 0.85, "Clients / load test", ["32 concurrent HTTP clients"])
    box(ax, 3.8, 4.05, 4.4, 0.95, "FastAPI app (4 workers)",
        ["psycopg3 pool + run_transaction()"], fill=NEUTRAL_FILL)
    box(ax, 3.8, 2.4, 4.4, 0.95, "HAProxy :26257",
        ["round-robin + health checks"], fill=NEUTRAL_FILL)
    xs = [0.3, 4.3, 8.3]
    for i, x in enumerate(xs):
        box(ax, x, 0.5, 3.4, 1.15, f"roach{i + 1}",
            [f"CockroachDB node {i + 1}", "replica of every range"], title_fill=BLUE)
        arrow(ax, 6.0, 2.4, x + 1.7, 1.65)
    arrow(ax, 6.0, 5.75, 6.0, 5.0, "HTTP / JSON")
    arrow(ax, 6.0, 4.05, 6.0, 3.35, "SQL (pgwire)")
    for x1, x2 in ((3.7, 4.3), (7.7, 8.3)):
        ax.annotate("", xy=(x1, 1.0), xytext=(x2, 1.0),
                    arrowprops=dict(arrowstyle="<|-|>", color=BLUE, lw=1.2))
    ax.text(6.0, 0.15, "Raft replication between nodes: 3 replicas of every range",
            ha="center", fontsize=7.8, color=INK2)
    ax.text(8.45, 2.88, "fallback: if HAProxy is down,\nthe app connects to the\nnodes' direct ports",
            fontsize=7.4, color=INK2, va="center")
    fig.savefig(OUT / "architecture.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def erd():
    fig, ax = plt.subplots(figsize=(7.4, 5.0))
    ax.set_xlim(0, 10.6); ax.set_ylim(0, 7.2); ax.axis("off")
    box(ax, 0.2, 4.4, 3.5, 2.2, "customers", [
        "PK id          UUID", "   full_name   STRING", "UK email       STRING",
        "   created_at  TIMESTAMPTZ"], title_fill=BLUE)
    box(ax, 0.2, 0.4, 3.5, 2.5, "accounts", [
        "PK id          UUID", "FK customer_id UUID", "   currency    STRING(3)",
        "   balance     DECIMAL >= 0", "   created_at  TIMESTAMPTZ"], title_fill=BLUE)
    box(ax, 6.4, 4.1, 4.1, 2.8, "transfers", [
        "PK id              UUID *", "FK from_account_id UUID", "FK to_account_id   UUID",
        "   amount          DECIMAL > 0", "   created_at      TIMESTAMPTZ",
        "* client-supplied idempotency key"], title_fill=BLUE)
    box(ax, 6.4, 0.4, 4.1, 2.5, "ledger_entries", [
        "PK id          UUID", "FK transfer_id UUID", "FK account_id  UUID",
        "   amount      DECIMAL (- debit)", "   created_at  TIMESTAMPTZ"], title_fill=BLUE)

    def rel(x1, y1, x2, y2, label, lx, ly, card1, card2, c1xy, c2xy):
        ax.plot([x1, x2], [y1, y2], color=INK2, lw=1.1)
        ax.text(lx, ly, label, fontsize=7.6, color=INK2, ha="center", va="center",
                bbox=dict(fc="white", ec="none", pad=1))
        ax.text(*c1xy, card1, fontsize=8, fontweight="bold", color=INK, ha="center")
        ax.text(*c2xy, card2, fontsize=8, fontweight="bold", color=INK, ha="center")

    rel(1.95, 4.4, 1.95, 2.9, "owns", 1.95, 3.65, "1", "N", (2.15, 4.15), (2.15, 3.0))
    rel(3.7, 2.4, 6.4, 5.5, "sends (from)", 4.75, 3.85, "1", "N", (3.9, 2.6), (6.2, 5.55))
    rel(3.7, 1.9, 6.4, 4.6, "receives (to)", 5.55, 3.15, "1", "N", (3.9, 1.65), (6.2, 4.2))
    rel(8.45, 4.1, 8.45, 2.9, "records", 8.45, 3.5, "1", "2", (8.65, 3.85), (8.65, 3.0))
    rel(3.7, 1.0, 6.4, 1.0, "is affected by", 5.05, 1.0, "1", "N", (3.9, 0.7), (6.2, 0.7))
    fig.savefig(OUT / "erd.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def timeline():
    d = json.loads((DATA / "node_kill.json").read_text())
    rows = {r["t"]: r for r in d["timeline"]}
    ts = list(range(min(rows), d["duration"] + 1))
    ok = [rows[t]["ok"] if t in rows else 0 for t in ts]
    failed = sum(r["failed"] for r in d["timeline"])

    fig, ax = plt.subplots(figsize=(7.2, 2.9))
    ax.axvspan(d["kill_at"], d["restart_at"], color=DOWN_BAND, lw=0)
    ax.text((d["kill_at"] + d["restart_at"]) / 2, 188, "roach2 stopped",
            ha="center", fontsize=8, color=INK2)
    ax.plot(ts, ok, color=BLUE, lw=2)
    ax.set_ylim(0, 200); ax.set_xlim(0, d["duration"])
    ax.set_xlabel("seconds since start of run")
    ax.set_ylabel("successful transfers / s")
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.text(d["duration"], 10, f"failed requests in whole run: {failed}", ha="right",
            fontsize=8, color=INK)
    fig.savefig(OUT / "timeline.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def per_node():
    runs = [("Steady load (60 s)", json.loads((DATA / "steady.json").read_text())),
            ("roach2 stopped at 20 s, restarted at 55 s (90 s)",
             json.loads((DATA / "node_kill.json").read_text()))]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.3), sharey=True)
    for ax, (title, d) in zip(axes, runs):
        nodes = ["1", "2", "3"]
        vals = [d["served_by_node"].get(n, 0) for n in reversed(nodes)]
        ax.barh([f"node {n}" for n in reversed(nodes)], vals, color=BLUE, height=0.55)
        for i, v in enumerate(vals):
            ax.text(v + max(vals) * 0.02, i, f"{v:,}", va="center", fontsize=8, color=INK)
        ax.set_title(title, fontsize=8.5, color=INK, loc="left")
        ax.set_xlim(0, max(vals) * 1.2)
        ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True)
        ax.set_xlabel("requests served")
    fig.tight_layout()
    fig.savefig(OUT / "per_node.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    architecture(); erd(); timeline(); per_node()
    print(f"figures written to {OUT}")


if __name__ == "__main__":
    main()
