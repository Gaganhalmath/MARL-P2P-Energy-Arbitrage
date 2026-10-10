"""PostgreSQL persistence for manual trades and settlement state."""

from __future__ import annotations

# standard library
import json
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

# third party
import psycopg
from psycopg.rows import dict_row

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS solarxchange_trades (
    trade_id TEXT PRIMARY KEY,
    seller_id TEXT NOT NULL,
    buyer_id TEXT NOT NULL,
    energy_kwh NUMERIC(14, 3) NOT NULL CHECK (energy_kwh > 0),
    price_per_kwh NUMERIC(14, 4) NOT NULL CHECK (price_per_kwh > 0),
    total_amount NUMERIC(16, 2) NOT NULL CHECK (total_amount >= 0),
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    settlement_submitted_at TIMESTAMPTZ,
    confirmed_at TIMESTAMPTZ,
    transaction_hash TEXT UNIQUE,
    block_number BIGINT,
    error_message TEXT,
    source_type TEXT NOT NULL DEFAULT 'manual',
    is_mock BOOLEAN NOT NULL DEFAULT FALSE,
    settlement_attempt_id UUID
);
CREATE INDEX IF NOT EXISTS solarxchange_trades_created_idx
    ON solarxchange_trades (created_at DESC);
CREATE TABLE IF NOT EXISTS solarxchange_migrations (
    migration_id TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

LEGACY_IMPORT_ID = "legacy_manual_trades_json_v1"


class TradeRepository:
    """Small connection-per-operation repository for PostgreSQL trade state."""

    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or os.getenv("DATABASE_URL", "")
        if not self.database_url:
            raise RuntimeError(
                "DATABASE_URL is required. Configure PostgreSQL "
                "before starting the API."
            )

    def _connect(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self.database_url, row_factory=dict_row)

    def initialize(self, legacy_json_path: Path | None = None) -> int:
        """Create schema and import legacy rows once without overwriting records."""
        imported = 0
        with self._connect() as connection:
            connection.execute(SCHEMA)
            already_imported = connection.execute(
                "SELECT 1 FROM solarxchange_migrations WHERE migration_id = %s",
                (LEGACY_IMPORT_ID,),
            ).fetchone()
            if already_imported:
                return 0

            if legacy_json_path and legacy_json_path.exists():
                try:
                    legacy_rows = json.loads(
                        legacy_json_path.read_text(encoding="utf-8")
                    )
                except (OSError, json.JSONDecodeError) as exc:
                    raise RuntimeError(
                        f"Could not read legacy trade history: {exc}"
                    ) from exc
                if not isinstance(legacy_rows, list):
                    raise RuntimeError("Legacy trade history must contain a JSON list.")
                for row in legacy_rows:
                    try:
                        if self._insert_legacy(connection, row):
                            imported += 1
                    except (KeyError, TypeError, ValueError) as exc:
                        logger.warning("Skipping invalid legacy trade record: %s", exc)

            connection.execute(
                "INSERT INTO solarxchange_migrations (migration_id) VALUES (%s) "
                "ON CONFLICT (migration_id) DO NOTHING",
                (LEGACY_IMPORT_ID,),
            )
        return imported

    @staticmethod
    def _insert_legacy(connection: psycopg.Connection[Any], row: Any) -> bool:
        if not isinstance(row, dict) or not row.get("trade_id"):
            raise ValueError("missing trade_id")
        energy = Decimal(
            str(row.get("volume_kwh", Decimal(str(row.get("energy_wh", 0))) / 1000))
        )
        price = Decimal(
            str(
                row.get(
                    "price_rs_per_kwh", Decimal(str(row.get("price_paisa", 0))) / 100
                )
            )
        )
        amount = Decimal(str(row.get("amount_rs", energy * price)))
        created_at = (
            _parse_datetime(row.get("created_at")) or datetime.now().astimezone()
        )
        submitted_at = _parse_datetime(row.get("settlement_submitted_at"))
        confirmed_at = _parse_datetime(row.get("confirmed_at"))
        status = str(row.get("status") or "AWAITING_SETTLEMENT")
        tx_hash = row.get("tx_hash")
        result = connection.execute(
            """INSERT INTO solarxchange_trades
               (trade_id, seller_id, buyer_id, energy_kwh, price_per_kwh,
            total_amount, status, created_at, settlement_submitted_at,
            confirmed_at, transaction_hash, block_number, error_message,
            source_type, is_mock)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                   'legacy_json', %s)
               ON CONFLICT DO NOTHING
               RETURNING trade_id""",
            (
                str(row["trade_id"]),
                str(row.get("seller_id") or row.get("seller") or "Unknown"),
                str(row.get("buyer_id") or row.get("buyer") or "Unknown"),
                energy,
                price,
                amount,
                status,
                created_at,
                submitted_at,
                confirmed_at,
                tx_hash,
                row.get("block_number"),
                row.get("error_message"),
                bool(tx_hash),
            ),
        )
        return result.fetchone() is not None

    def create_trade(
        self,
        seller_id: str,
        buyer_id: str,
        energy_kwh: float,
        price_per_kwh: float,
    ) -> dict[str, Any]:
        trade_id = f"trade_{uuid4().hex[:12]}"
        energy = Decimal(str(energy_kwh)).quantize(Decimal("0.001"))
        price = Decimal(str(price_per_kwh)).quantize(Decimal("0.01"))
        amount = (energy * price).quantize(Decimal("0.01"))
        with self._connect() as connection:
            row = connection.execute(
                """INSERT INTO solarxchange_trades
                   (trade_id, seller_id, buyer_id, energy_kwh, price_per_kwh,
                    total_amount, status, created_at, source_type)
                   VALUES (%s, %s, %s, %s, %s, %s, 'AWAITING_SETTLEMENT',
                           CURRENT_TIMESTAMP, 'manual')
                   RETURNING *""",
                (trade_id, seller_id, buyer_id, energy, price, amount),
            ).fetchone()
        return _to_api_trade(row)

    def recent_trades(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM solarxchange_trades ORDER BY created_at DESC LIMIT %s",
                (limit,),
            ).fetchall()
        return [_to_api_trade(row) for row in rows]

    def reconcile_confirmed_chain_trades(
        self, chain_trades: list[dict[str, Any]]
    ) -> int:
        """Upgrade imported mock rows only when the exact hash is chain-confirmed."""
        reconciled = 0
        with self._connect() as connection:
            for chain_trade in chain_trades:
                tx_hash = chain_trade.get("tx_hash")
                if not tx_hash or not chain_trade.get("settled"):
                    continue
                timestamp = chain_trade.get("timestamp")
                confirmed_at = (
                    datetime.fromtimestamp(int(timestamp), timezone.utc)
                    if timestamp
                    else None
                )
                updated = connection.execute(
                    """UPDATE solarxchange_trades
                       SET is_mock = FALSE, status = 'CONFIRMED',
                           block_number = COALESCE(block_number, %s),
                           confirmed_at = COALESCE(confirmed_at, %s)
                       WHERE transaction_hash = %s AND is_mock = TRUE
                       RETURNING trade_id""",
                    (chain_trade.get("block_number"), confirmed_at, tx_hash),
                ).fetchone()
                reconciled += updated is not None
        return reconciled

    def all_trades(self, limit: int = 500) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM solarxchange_trades ORDER BY created_at DESC LIMIT %s",
                (limit,),
            ).fetchall()
        return [_to_api_trade(row) for row in rows]

    def claim_unsettled(self) -> list[dict[str, Any]]:
        """Atomically claim eligible trades so concurrent requests cannot resubmit."""
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT * FROM solarxchange_trades
                   WHERE status IN ('COMPLETED', 'AWAITING_SETTLEMENT')
                     AND transaction_hash IS NULL
                     AND settlement_attempt_id IS NULL
                   ORDER BY created_at
                   FOR UPDATE SKIP LOCKED"""
            ).fetchall()
            claimed = []
            for row in rows:
                attempt_id = uuid4()
                updated = connection.execute(
                    """UPDATE solarxchange_trades
                       SET status = 'AWAITING_SETTLEMENT', settlement_attempt_id = %s,
                           error_message = NULL
                       WHERE trade_id = %s
                       RETURNING *""",
                    (attempt_id, row["trade_id"]),
                ).fetchone()
                claimed.append(_to_api_trade(updated))
        return claimed

    def has_unsettled(self) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM solarxchange_trades
                       WHERE status IN ('COMPLETED', 'AWAITING_SETTLEMENT')
                         AND transaction_hash IS NULL
                         AND settlement_attempt_id IS NULL
                   ) AS has_unsettled"""
            ).fetchone()
        return bool(row["has_unsettled"])

    def mark_submitted(
        self, trade_id: str, attempt_id: str, transaction_hash: str
    ) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                """UPDATE solarxchange_trades
                   SET status = 'SETTLEMENT_SUBMITTED', transaction_hash = %s,
                       settlement_submitted_at = CURRENT_TIMESTAMP
                   WHERE trade_id = %s AND settlement_attempt_id = %s
                     AND transaction_hash IS NULL
                   RETURNING *""",
                (transaction_hash, trade_id, attempt_id),
            ).fetchone()
        if row is None:
            raise RuntimeError(f"Settlement claim lost for trade {trade_id}.")
        return _to_api_trade(row)

    def mark_confirmed(
        self, trade_id: str, attempt_id: str, block_number: int | None
    ) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute(
                """UPDATE solarxchange_trades
                   SET status = 'CONFIRMED', confirmed_at = CURRENT_TIMESTAMP,
                       block_number = %s, settlement_attempt_id = NULL,
                       error_message = NULL
                   WHERE trade_id = %s AND settlement_attempt_id = %s
                     AND transaction_hash IS NOT NULL
                   RETURNING *""",
                (block_number, trade_id, attempt_id),
            ).fetchone()
        if row is None:
            raise RuntimeError(f"Could not confirm persisted trade {trade_id}.")
        return _to_api_trade(row)

    def mark_failed(
        self, trade_id: str, attempt_id: str, message: str
    ) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """UPDATE solarxchange_trades
                   SET status = 'FAILED', error_message = %s,
                       settlement_attempt_id = NULL
                   WHERE trade_id = %s AND settlement_attempt_id = %s
                   RETURNING *""",
                (message[:2000], trade_id, attempt_id),
            ).fetchone()
        return _to_api_trade(row) if row else None


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.astimezone()


def _to_api_trade(row: Any) -> dict[str, Any]:
    trade = dict(row)
    is_mock = bool(trade["is_mock"])
    status = "HISTORICAL_MOCK" if is_mock else trade["status"]
    return {
        "trade_id": trade["trade_id"],
        "seller": trade["seller_id"],
        "buyer": trade["buyer_id"],
        "seller_id": trade["seller_id"],
        "buyer_id": trade["buyer_id"],
        "volume_kwh": float(trade["energy_kwh"]),
        "price_rs_per_kwh": float(trade["price_per_kwh"]),
        "amount_rs": float(trade["total_amount"]),
        "status": status,
        "created_at": trade["created_at"].isoformat(),
        "settlement_submitted_at": (
            trade["settlement_submitted_at"].isoformat()
            if trade["settlement_submitted_at"]
            else None
        ),
        "confirmed_at": trade["confirmed_at"].isoformat()
        if trade["confirmed_at"]
        else None,
        "tx_hash": trade["transaction_hash"],
        "block_number": trade["block_number"],
        "error_message": trade["error_message"],
        "source_type": trade["source_type"],
        "is_mock": is_mock,
        "settlement_attempt_id": (
            str(trade["settlement_attempt_id"])
            if trade["settlement_attempt_id"]
            else None
        ),
    }
