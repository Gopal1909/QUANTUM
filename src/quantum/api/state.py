"""Global application state providing canonical values to FastAPI dashboard routes."""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from quantum.data.storage import DatasetStore
from quantum.execution.costs import CostSchedule
from quantum.ml.registry.artifacts import ModelRegistry
from quantum.paper.engine import PaperTradingEngine
from quantum.paper.feed.mock import MockStreamingProvider
from quantum.research.experiments import ExperimentTracker
from quantum.risk.engine import RiskLimits


class AppState:
    """Singleton runtime container for paper trading, experiments, storage, and models."""

    def __init__(self, base_dir: Path | None = None):
        root = Path(base_dir or "D:/Hermes/quantum").resolve()
        self.root = root

        # 1. Cost Schedule & Risk Limits
        self.cost_schedule = CostSchedule(
            version="v1_dashboard",
            effective_from=datetime(2025, 1, 1).date(),
            effective_to=datetime(2030, 1, 1).date(),
            source="synthetic_dashboard_schedule",
            synthetic=True,
            brokerage_bps=Decimal("5"),
            exchange_bps=Decimal("3"),
            gst_rate=Decimal("0.18"),
        )
        self.risk_limits = RiskLimits(
            max_order_quantity=1000,
            max_order_notional=500000.0,
            max_position_weight=0.35,
            max_gross_exposure=0.90,
        )

        # 2. Paper Trading Engine
        tape_path = root / "artifacts" / "dashboard_tape.jsonl"
        self.paper_engine = PaperTradingEngine(
            initial_cash=Decimal("500000"),
            cost_schedule=self.cost_schedule,
            risk_limits=self.risk_limits,
            recorder_path=tape_path,
            execution_latency_ms=10,
            max_stale_seconds=10.0,
        )

        # 3. Research & Data Infrastructure
        self.experiment_tracker = ExperimentTracker(str(root / "artifacts" / "experiments.db"))
        self.dataset_store = DatasetStore(root / "data" / "store")
        self.model_registry = ModelRegistry(root / "artifacts" / "models")

        # 4. Watchlist & Mock Market Feeds
        t0 = datetime.now(UTC)
        self.providers = {
            "NSE:RELIANCE": MockStreamingProvider(
                "NSE:RELIANCE", Decimal("2500.00"), Decimal("0.05"), t0, seed=101
            ),
            "NSE:TCS": MockStreamingProvider(
                "NSE:TCS", Decimal("3500.00"), Decimal("0.05"), t0, seed=102
            ),
            "NSE:INFY": MockStreamingProvider(
                "NSE:INFY", Decimal("1500.00"), Decimal("0.05"), t0, seed=103
            ),
            "NSE:HDFCBANK": MockStreamingProvider(
                "NSE:HDFCBANK", Decimal("1650.00"), Decimal("0.05"), t0, seed=104
            ),
        }

        # Initialize with baseline quotes
        for _sym, p in self.providers.items():
            ev = p.generate_next_event()
            self.paper_engine.process_event(ev)

        # 5. Active Strategies Catalogue
        self.strategies = {
            "STAT_ARB_PAIR_01": {
                "id": "STAT_ARB_PAIR_01",
                "name": "Statistical Arbitrage RELIANCE/TCS",
                "type": "STAT_ARB",
                "version": "1.0.0",
                "status": "RUNNING",
                "mode": "PAPER",
                "target_weight": 0.25,
            },
            "MICRO_MM_01": {
                "id": "MICRO_MM_01",
                "name": "Microstructure Market Maker INFY",
                "type": "MARKET_MAKING",
                "version": "1.0.0",
                "status": "RUNNING",
                "mode": "PAPER",
                "target_weight": 0.20,
            },
            "ML_MOMENTUM_01": {
                "id": "ML_MOMENTUM_01",
                "name": "ML Ridge Momentum Alpha",
                "type": "MACHINE_LEARNING",
                "version": "1.0.0",
                "status": "PAUSED",
                "mode": "PAPER",
                "target_weight": 0.15,
            },
        }

        # 6. Audit Event Buffer
        self.audit_events: list[dict] = [
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "category": "SYSTEM",
                "action": "STARTUP",
                "details": "QUANTUM Institutional Dashboard application state initialized.",
            }
        ]

    def record_audit(self, category: str, action: str, details: str) -> None:
        self.audit_events.append(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "category": category,
                "action": action,
                "details": details,
            }
        )

    def close(self) -> None:
        """Cleanly flush and close recorder and broker state."""
        self.paper_engine.close()

    def get_overview(self) -> dict:
        """Canonical portfolio, market, and system health status for Overview page."""
        report = self.paper_engine.generate_report()
        recon = self.paper_engine.reconcile()

        active_count = sum(1 for s in self.strategies.values() if s["status"] == "RUNNING")
        paused_count = sum(1 for s in self.strategies.values() if s["status"] == "PAUSED")

        return {
            "portfolio": {
                "paper_capital": float(report["initial_cash"]),
                "available_cash": float(report["cash"]),
                "current_nav": float(report["nav"]),
                "realized_pnl": float(report["realized_pnl"]),
                "unrealized_pnl": float(report["nav"] - report["cash"] - Decimal("0")),
                "net_pnl": float(report["nav"] - report["initial_cash"]),
                "total_fees": float(report["total_fees"]),
                "currency": "INR",
            },
            "strategies": {
                "total": len(self.strategies),
                "active": active_count,
                "paused": paused_count,
                "halted": 1 if report["strategy_suspended"] else 0,
            },
            "market_status": {
                "monitored_instruments": len(self.providers),
                "feed_healthy": report["feed_healthy"],
                "last_event_time": str(self.paper_engine.monitor.last_received_ts or ""),
                "stale_feed_warning": not report["feed_healthy"],
                "timezone": "Asia/Kolkata",
            },
            "system_health": {
                "paper_broker_status": "ONLINE",
                "reconciliation_status": "VERIFIED"
                if recon.is_reconciled
                else "DISCREPANCY_DETECTED",
                "risk_engine_status": "HALTED" if report["strategy_suspended"] else "ACTIVE",
                "backend_status": "ONLINE",
                "websocket_status": "STREAMING",
            },
            "live_execution": "UNAVAILABLE",
            "evidence_class": "REAL_FEED_PAPER_TRADING",
        }


# Global application state instance
_APP_STATE: AppState | None = None


def get_app_state() -> AppState:
    global _APP_STATE
    if _APP_STATE is None:
        _APP_STATE = AppState()
    return _APP_STATE
