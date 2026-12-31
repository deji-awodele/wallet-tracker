import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from db import connect, upsert_launch, upsert_migration, dev_history


def ev(mint, dev):
    return {"mint": mint, "traderPublicKey": dev, "name": "Test", "symbol": "TST",
            "solAmount": 0.5, "marketCapSol": 30.0, "txType": "create", "_raw": "{}"}


def test_launch_dedupe_and_dev_history(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert upsert_launch(conn, ev("M1", "DEV1"), 1000)
    assert not upsert_launch(conn, ev("M1", "DEV1"), 1001)  # dupe ignored
    assert upsert_launch(conn, ev("M2", "DEV1"), 1002)
    assert upsert_migration(conn, {"mint": "M1", "signature": "s", "_raw": "{}"}, 2000)
    h = dev_history(conn, "DEV1")
    assert h["launches"] == 2 and h["graduated"] == 1 and h["graduation_rate"] == 0.5
    w = conn.execute("SELECT category FROM wallets WHERE address='DEV1'").fetchone()
    assert w["category"] == "dev"
