"""Focused PostgreSQL persistence tests; DATABASE_URL must target a *_test DB."""

from __future__ import annotations

# standard library
import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

# third party
import pytest
from psycopg.errors import UniqueViolation

# local
from p2p_energy_trading.trade_repository import TradeRepository


@pytest.fixture
def repository() -> TradeRepository:
    database_url = os.getenv("DATABASE_URL", "")
    database_name = urlparse(database_url).path.lstrip("/").split("?", 1)[0]
    if not database_url or not database_name.endswith("_test"):
        pytest.skip("Set DATABASE_URL to a dedicated database ending in _test.")
    repo = TradeRepository(database_url)
    repo.initialize()
    with repo._connect() as connection:
        connection.execute("TRUNCATE solarxchange_trades, solarxchange_migrations")
    return repo


def test_create_and_settlement_transitions_persist(repository: TradeRepository) -> None:
    trade = repository.create_trade("solar_01", "college", 2.5, 5.2)
    claimed = repository.claim_unsettled()

    assert trade["status"] == "AWAITING_SETTLEMENT"
    assert len(claimed) == 1
    assert repository.claim_unsettled() == []

    submitted = repository.mark_submitted(
        trade["trade_id"], claimed[0]["settlement_attempt_id"], "0x" + "a" * 64
    )
    confirmed = repository.mark_confirmed(
        trade["trade_id"], claimed[0]["settlement_attempt_id"], 37
    )

    assert submitted["status"] == "SETTLEMENT_SUBMITTED"
    assert confirmed["status"] == "CONFIRMED"
    assert confirmed["block_number"] == 37
    assert repository.recent_trades()[0]["tx_hash"] == "0x" + "a" * 64
    restarted_repository = TradeRepository(repository.database_url)
    assert restarted_repository.recent_trades()[0]["status"] == "CONFIRMED"


def test_legacy_import_is_idempotent_and_never_overwrites(
    repository: TradeRepository, tmp_path: Path
) -> None:
    original = repository.create_trade("solar_01", "college", 1.0, 3.0)
    legacy = [
        {
            "trade_id": original["trade_id"],
            "seller": "solar_02",
            "buyer": "consumer_01",
            "volume_kwh": 99,
            "price_rs_per_kwh": 99,
            "amount_rs": 9801,
            "status": "SETTLEMENT_SUBMITTED",
            "created_at": "2026-01-01T00:00:00+00:00",
            "tx_hash": "0x" + "b" * 64,
        },
        {
            "trade_id": "legacy_1",
            "seller": "solar_03",
            "buyer": "college",
            "volume_kwh": 4,
            "price_rs_per_kwh": 5,
            "amount_rs": 20,
            "status": "COMPLETED",
            "created_at": "2026-01-02T00:00:00+00:00",
        },
    ]
    legacy_path = tmp_path / "manual_trades.json"
    legacy_path.write_text(json.dumps(legacy), encoding="utf-8")

    repository.initialize(legacy_path)
    repository.initialize(legacy_path)
    trades = {trade["trade_id"]: trade for trade in repository.all_trades()}

    assert trades[original["trade_id"]]["volume_kwh"] == 1
    assert trades["legacy_1"]["volume_kwh"] == 4
    assert trades["legacy_1"]["source_type"] == "legacy_json"
    assert trades[original["trade_id"]]["is_mock"] is False


def test_legacy_hash_is_marked_historical_mock(
    repository: TradeRepository, tmp_path: Path
) -> None:
    legacy_path = tmp_path / "manual_trades.json"
    legacy_path.write_text(
        json.dumps(
            [
                {
                    "trade_id": "legacy_hash",
                    "seller": "solar_01",
                    "buyer": "college",
                    "volume_kwh": 1,
                    "price_rs_per_kwh": 5,
                    "amount_rs": 5,
                    "created_at": "2026-01-01T00:00:00+00:00",
                    "tx_hash": "0x" + "c" * 64,
                }
            ]
        ),
        encoding="utf-8",
    )

    repository.initialize(legacy_path)
    imported = repository.recent_trades()[0]

    assert imported["status"] == "HISTORICAL_MOCK"
    assert imported["is_mock"] is True


def test_only_confirmed_chain_hash_reconciles_legacy_mock(
    repository: TradeRepository, tmp_path: Path
) -> None:
    confirmed_hash = "0x" + "f" * 64
    legacy_path = tmp_path / "manual_trades.json"
    legacy_path.write_text(
        json.dumps(
            [
                {
                    "trade_id": "legacy_confirmed",
                    "seller": "solar_01",
                    "buyer": "college",
                    "volume_kwh": 1,
                    "price_rs_per_kwh": 5,
                    "amount_rs": 5,
                    "created_at": "2026-01-01T00:00:00+00:00",
                    "tx_hash": confirmed_hash,
                },
                {
                    "trade_id": "legacy_unverified",
                    "seller": "solar_02",
                    "buyer": "college",
                    "volume_kwh": 1,
                    "price_rs_per_kwh": 5,
                    "amount_rs": 5,
                    "created_at": "2026-01-02T00:00:00+00:00",
                    "tx_hash": "0x" + "e" * 64,
                },
            ]
        ),
        encoding="utf-8",
    )
    repository.initialize(legacy_path)

    reconciled = repository.reconcile_confirmed_chain_trades(
        [
            {
                "tx_hash": confirmed_hash,
                "settled": True,
                "block_number": 71,
                "timestamp": 1767225600,
            }
        ]
    )
    trades = {trade["trade_id"]: trade for trade in repository.all_trades()}

    assert reconciled == 1
    assert trades["legacy_confirmed"]["status"] == "CONFIRMED"
    assert trades["legacy_confirmed"]["is_mock"] is False
    assert trades["legacy_confirmed"]["block_number"] == 71
    assert trades["legacy_unverified"]["status"] == "HISTORICAL_MOCK"
    assert trades["legacy_unverified"]["is_mock"] is True


def test_hashes_are_unique(repository: TradeRepository) -> None:
    trades = [
        repository.create_trade("solar_01", "college", 1, 4),
        repository.create_trade("solar_02", "college", 1, 4),
    ]
    claimed = repository.claim_unsettled()
    tx_hash = "0x" + "d" * 64
    repository.mark_submitted(
        trades[0]["trade_id"], claimed[0]["settlement_attempt_id"], tx_hash
    )

    with pytest.raises(UniqueViolation):
        repository.mark_submitted(
            trades[1]["trade_id"], claimed[1]["settlement_attempt_id"], tx_hash
        )


def test_failed_settlement_state_persists_error(repository: TradeRepository) -> None:
    trade = repository.create_trade("solar_04", "consumer_01", 1.25, 4.75)
    claimed = repository.claim_unsettled()[0]

    failed = repository.mark_failed(
        trade["trade_id"],
        claimed["settlement_attempt_id"],
        "Simulated receipt timeout",
    )

    assert failed["status"] == "FAILED"
    assert failed["error_message"] == "Simulated receipt timeout"
    assert repository.recent_trades()[0]["status"] == "FAILED"


def test_two_websocket_clients_receive_trade_and_settlement_events(
    repository: TradeRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    # third party
    from fastapi.testclient import TestClient

    # local
    from p2p_energy_trading import server

    monkeypatch.setattr(server, "trade_repository", repository)
    monkeypatch.setattr(
        server, "LEGACY_TRADE_LEDGER_PATH", Path("/missing/legacy.json")
    )

    class FakeBlockchain:
        configured = True

        @staticmethod
        def resolve_party(agent_id: str) -> str:
            return f"0x{agent_id.encode().hex():0<40}"[-40:]

        @staticmethod
        def settle_trade(*args: Any, on_submitted: Any, on_confirmed: Any) -> str:
            tx_hash = "0x" + "e" * 64
            on_submitted(tx_hash)
            on_confirmed(tx_hash, 123)
            return tx_hash

    monkeypatch.setattr(server, "blockchain", FakeBlockchain())

    def receive_event(socket: Any, event_name: str) -> dict[str, Any]:
        while True:
            message = socket.receive_json()
            if message.get("event") == event_name:
                return message

    with TestClient(server.app) as client:
        with client.websocket_connect("/ws/live") as device_a:
            with client.websocket_connect("/ws/live") as device_b:
                device_a.receive_json()
                device_b.receive_json()
                response = client.post(
                    "/api/trade",
                    json={
                        "agent_id": "solar_01",
                        "counterparty_id": "college",
                        "volume_kwh": 1.5,
                        "price_rs_per_kwh": 5.25,
                    },
                )
                assert response.status_code == 201
                trade_id = response.json()["trade_id"]
                assert (
                    receive_event(device_a, "trade_created")["trade"]["trade_id"]
                    == trade_id
                )
                assert (
                    receive_event(device_b, "trade_created")["trade"]["trade_id"]
                    == trade_id
                )

                settled = client.post("/api/blockchain/settle")
                assert settled.status_code == 201
                assert settled.json()["transactions"] == [
                    {"trade_id": trade_id, "tx_hash": "0x" + "e" * 64}
                ]
                for event_name in (
                    "settlement_started",
                    "transaction_hash_recorded",
                    "settlement_confirmed",
                ):
                    assert receive_event(device_a, event_name)
                    assert receive_event(device_b, event_name)

    persisted = next(
        item for item in repository.all_trades() if item["trade_id"] == trade_id
    )
    assert persisted["status"] == "CONFIRMED"
    assert persisted["block_number"] == 123
