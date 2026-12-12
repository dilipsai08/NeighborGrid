"""Settlement fee calculations and append-only SQLite ledger."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any

from graph.state import LedgerEntry, Trade


@dataclass(frozen=True)
class FeeSchedule:
    wheeling_inr_per_kwh: float
    platform_fee_inr_per_kwh: float
    buyer_fee_fraction: float
    seller_fee_fraction: float
    additional_surcharge_each_side_inr_per_kwh: float

    @property
    def buyer_addon_inr_per_kwh(self) -> float:
        return (
            self.wheeling_inr_per_kwh
            + self.platform_fee_inr_per_kwh * self.buyer_fee_fraction
            + self.additional_surcharge_each_side_inr_per_kwh
        )

    @property
    def seller_deduction_inr_per_kwh(self) -> float:
        return (
            self.platform_fee_inr_per_kwh * self.seller_fee_fraction
            + self.additional_surcharge_each_side_inr_per_kwh
        )

    @property
    def total_fee_inr_per_kwh(self) -> float:
        return self.buyer_addon_inr_per_kwh + self.seller_deduction_inr_per_kwh


def extract_fee_schedule(charges: dict[str, Any]) -> FeeSchedule:
    """Build a FeeSchedule strictly from validated `config/charges.yaml` data."""
    wheeling = float(charges["wheeling_charge"]["rate_inr_per_kwh"])
    platform = charges["platform_transaction_fee"]
    platform_fee = float(platform["rate_inr_per_kwh"])
    allocation = platform["allocation"]
    buyer_fraction = float(allocation["buyer_fraction"])
    seller_fraction = float(allocation["seller_fraction"])
    surcharge = charges.get("surcharge_treatment", {})
    addl_surcharge = float(surcharge.get("additional_surcharge_inr_per_kwh_each_side", 0.0))

    return FeeSchedule(
        wheeling_inr_per_kwh=wheeling,
        platform_fee_inr_per_kwh=platform_fee,
        buyer_fee_fraction=buyer_fraction,
        seller_fee_fraction=seller_fraction,
        additional_surcharge_each_side_inr_per_kwh=addl_surcharge,
    )


def settle_trades(
    interval: int,
    trades: list[Trade],
    charges: dict[str, Any],
) -> list[LedgerEntry]:
    """Convert cleared trades into settled LedgerEntry records using config charges."""
    if not 0 <= interval <= 95:
        raise ValueError("interval must be in 0..95")

    fees = extract_fee_schedule(charges)
    entries: list[LedgerEntry] = []
    for trade in trades:
        gross = trade.quantity_kwh * trade.price_inr_per_kwh
        buyer_charge = gross + trade.quantity_kwh * fees.buyer_addon_inr_per_kwh
        seller_credit = gross - trade.quantity_kwh * fees.seller_deduction_inr_per_kwh
        if seller_credit < 0:
            raise ValueError(
                f"seller credit became negative ({seller_credit:.4f}) for trade {trade}"
            )
        entries.append(
            LedgerEntry(
                interval=interval,
                trade=trade,
                buyer_charge_inr=round(buyer_charge, 6),
                seller_credit_inr=round(seller_credit, 6),
            )
        )
    return entries


def summarize_settlement(entries: list[LedgerEntry]) -> dict[str, Any]:
    """Aggregate settlement totals from a list of LedgerEntry records."""
    total_qty = sum(entry.trade.quantity_kwh for entry in entries)
    total_gross = sum(
        entry.trade.quantity_kwh * entry.trade.price_inr_per_kwh for entry in entries
    )
    total_buyer_charge = sum(entry.buyer_charge_inr for entry in entries)
    total_seller_credit = sum(entry.seller_credit_inr for entry in entries)
    weighted_avg_price = (total_gross / total_qty) if total_qty > 0 else 0.0

    return {
        "trade_count": len(entries),
        "total_quantity_kwh": round(total_qty, 6),
        "weighted_avg_price_inr_per_kwh": round(weighted_avg_price, 6),
        "total_gross_inr": round(total_gross, 6),
        "total_buyer_charge_inr": round(total_buyer_charge, 6),
        "total_seller_credit_inr": round(total_seller_credit, 6),
        "total_fees_inr": round(total_buyer_charge - total_seller_credit, 6),
    }


class SQLiteLedger:
    """Append-only SQLite ledger standing in for blockchain settlement."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS ledger_meta (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seed INTEGER NOT NULL,
                replay_date TEXT NOT NULL,
                charges_status TEXT NOT NULL,
                legal_disclaimer TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS ledger_entries (
                entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
                interval INTEGER NOT NULL CHECK (interval BETWEEN 0 AND 95),
                buyer_id TEXT NOT NULL,
                seller_id TEXT NOT NULL,
                quantity_kwh REAL NOT NULL CHECK (quantity_kwh > 0),
                price_inr_per_kwh REAL NOT NULL CHECK (price_inr_per_kwh > 0),
                buyer_charge_inr REAL NOT NULL,
                seller_credit_inr REAL NOT NULL,
                iteration INTEGER NOT NULL CHECK (iteration BETWEEN 0 AND 2),
                status TEXT NOT NULL,
                CHECK (buyer_id != seller_id)
            );

            CREATE TRIGGER IF NOT EXISTS prevent_ledger_update
            BEFORE UPDATE ON ledger_entries
            BEGIN
                SELECT RAISE(ABORT, 'ledger is append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS prevent_ledger_delete
            BEFORE DELETE ON ledger_entries
            BEGIN
                SELECT RAISE(ABORT, 'ledger is append-only');
            END;
            """
        )
        self._conn.commit()

    def record_metadata(
        self,
        seed: int,
        replay_date: str,
        charges: dict[str, Any],
    ) -> None:
        meta = charges["metadata"]
        created_at = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            """
            INSERT INTO ledger_meta (seed, replay_date, charges_status, legal_disclaimer, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                int(seed),
                str(replay_date),
                str(meta["status"]),
                str(meta["legal_disclaimer"]),
                created_at,
            ),
        )
        self._conn.commit()

    def get_metadata(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM ledger_meta ORDER BY id ASC").fetchall()
        return [dict(row) for row in rows]

    def append(
        self,
        entries: list[LedgerEntry],
        iteration: int = 0,
        status: str = "settled",
    ) -> None:
        if not 0 <= iteration <= 2:
            raise ValueError("iteration must be in 0..2")
        if not entries:
            return
        self._conn.executemany(
            """
            INSERT INTO ledger_entries (
                interval, buyer_id, seller_id, quantity_kwh, price_inr_per_kwh,
                buyer_charge_inr, seller_credit_inr, iteration, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    entry.interval,
                    entry.trade.buyer_id,
                    entry.trade.seller_id,
                    entry.trade.quantity_kwh,
                    entry.trade.price_inr_per_kwh,
                    entry.buyer_charge_inr,
                    entry.seller_credit_inr,
                    iteration,
                    status,
                )
                for entry in entries
            ],
        )
        self._conn.commit()

    @staticmethod
    def _row_to_entry(row: sqlite3.Row) -> LedgerEntry:
        return LedgerEntry(
            interval=int(row["interval"]),
            trade=Trade(
                buyer_id=str(row["buyer_id"]),
                seller_id=str(row["seller_id"]),
                quantity_kwh=float(row["quantity_kwh"]),
                price_inr_per_kwh=float(row["price_inr_per_kwh"]),
            ),
            buyer_charge_inr=float(row["buyer_charge_inr"]),
            seller_credit_inr=float(row["seller_credit_inr"]),
        )

    def read_all(self) -> list[LedgerEntry]:
        rows = self._conn.execute(
            "SELECT * FROM ledger_entries ORDER BY entry_id ASC"
        ).fetchall()
        return [self._row_to_entry(row) for row in rows]

    def read_interval(self, interval: int) -> list[LedgerEntry]:
        rows = self._conn.execute(
            "SELECT * FROM ledger_entries WHERE interval = ? ORDER BY entry_id ASC",
            (interval,),
        ).fetchall()
        return [self._row_to_entry(row) for row in rows]

    def count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()
        return int(row[0])

    def summary(self) -> dict[str, Any]:
        return summarize_settlement(self.read_all())

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> SQLiteLedger:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
