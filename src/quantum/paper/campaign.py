"""Prospective Paper Trading Campaign Manager and Daily Audit Ledger."""

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True, kw_only=True)
class CampaignConfig:
    campaign_id: str
    strategy_id: str
    strategy_code_version: str
    dataset_provenance: str
    market_data_provider: str
    start_date: date
    evaluation_end_date: date
    initial_simulated_capital: Decimal
    cost_schedule_version: str
    risk_policy_id: str
    trading_calendar: str
    parameters: dict = field(default_factory=dict)
    config_hash: str | None = None

    def calculate_hash(self) -> str:
        payload = {
            "campaign_id": self.campaign_id,
            "strategy_id": self.strategy_id,
            "strategy_code_version": self.strategy_code_version,
            "dataset_provenance": self.dataset_provenance,
            "market_data_provider": self.market_data_provider,
            "initial_simulated_capital": str(self.initial_simulated_capital),
            "cost_schedule_version": self.cost_schedule_version,
            "risk_policy_id": self.risk_policy_id,
            "trading_calendar": self.trading_calendar,
            "parameters": self.parameters,
        }
        serialized = json.dumps(payload, sort_keys=True)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


@dataclass(frozen=True, kw_only=True)
class SessionAuditRecord:
    session_id: str
    session_date: date
    status: str  # COMPLETED, NO_TRADES, FAILED, HALTED_RISK
    nav: Decimal
    cash: Decimal
    positions: dict[str, int]
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    gross_return: float
    net_return: float
    fees: Decimal
    slippage_bps: float
    turnover: Decimal
    exposure_gross: float
    exposure_net: float
    drawdown: float
    trade_count: int
    feed_quality_alerts: int
    is_reconciled: bool


class PaperCampaignManager:
    """Manages immutable prospective paper-trading campaigns and audit session ledgers."""

    def __init__(self, storage_dir: Path | str):
        self.storage_dir = Path(storage_dir).resolve()
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def create_campaign(self, config: CampaignConfig) -> CampaignConfig:
        """Register a new prospective campaign. Configurations are strictly immutable."""
        clean_id = config.campaign_id.replace(":", "_").replace("/", "_").replace("\\", "_")
        target_dir = self.storage_dir / clean_id

        if target_dir.exists():
            raise ValueError(
                f"Campaign {config.campaign_id} already exists. Campaign configurations are strictly immutable; create a new campaign identifier."
            )

        target_dir.mkdir(parents=True, exist_ok=True)

        # Calculate deterministic configuration hash
        cfg_hash = config.calculate_hash()
        saved_config = CampaignConfig(
            campaign_id=config.campaign_id,
            strategy_id=config.strategy_id,
            strategy_code_version=config.strategy_code_version,
            dataset_provenance=config.dataset_provenance,
            market_data_provider=config.market_data_provider,
            start_date=config.start_date,
            evaluation_end_date=config.evaluation_end_date,
            initial_simulated_capital=config.initial_simulated_capital,
            cost_schedule_version=config.cost_schedule_version,
            risk_policy_id=config.risk_policy_id,
            trading_calendar=config.trading_calendar,
            parameters=config.parameters,
            config_hash=cfg_hash,
        )

        manifest = asdict(saved_config)
        manifest["start_date"] = manifest["start_date"].isoformat()
        manifest["evaluation_end_date"] = manifest["evaluation_end_date"].isoformat()
        manifest["initial_simulated_capital"] = str(manifest["initial_simulated_capital"])

        with open(target_dir / "manifest.json", "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)

        return saved_config

    def record_session(self, campaign_id: str, session: SessionAuditRecord) -> None:
        """Append a daily session audit record to the campaign ledger."""
        clean_id = campaign_id.replace(":", "_").replace("/", "_").replace("\\", "_")
        target_dir = self.storage_dir / clean_id

        if not target_dir.exists():
            raise FileNotFoundError(f"Campaign {campaign_id} not registered")

        rec = asdict(session)
        rec["session_date"] = rec["session_date"].isoformat()
        rec["nav"] = str(rec["nav"])
        rec["cash"] = str(rec["cash"])
        rec["realized_pnl"] = str(rec["realized_pnl"])
        rec["unrealized_pnl"] = str(rec["unrealized_pnl"])
        rec["fees"] = str(rec["fees"])
        rec["turnover"] = str(rec["turnover"])

        with open(target_dir / "sessions.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    def get_campaign_summary(self, campaign_id: str) -> dict:
        """Compute aggregated prospective campaign statistics across all sessions."""
        clean_id = campaign_id.replace(":", "_").replace("/", "_").replace("\\", "_")
        target_dir = self.storage_dir / clean_id

        if not target_dir.exists():
            raise FileNotFoundError(f"Campaign {campaign_id} not registered")

        sess_file = target_dir / "sessions.jsonl"
        sessions = []
        if sess_file.exists():
            with open(sess_file, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        sessions.append(json.loads(line))

        total_sessions = len(sessions)
        trading_sessions = sum(1 for s in sessions if s["status"] == "COMPLETED")
        no_trade_sessions = sum(1 for s in sessions if s["status"] == "NO_TRADES")
        failed_sessions = sum(1 for s in sessions if s["status"] in {"FAILED", "HALTED_RISK"})
        total_trades = sum(s["trade_count"] for s in sessions)

        daily_returns = [float(s["net_return"]) for s in sessions]
        max_dd = max([float(s["drawdown"]) for s in sessions], default=0.0)

        cum_return = 0.0
        for r in daily_returns:
            cum_return = (1.0 + cum_return) * (1.0 + r) - 1.0

        sharpe = 0.0
        if len(daily_returns) > 1:
            mean_r = sum(daily_returns) / len(daily_returns)
            var_r = sum((r - mean_r) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
            std_r = math.sqrt(var_r)
            if std_r > 1e-9:
                sharpe = (mean_r / std_r) * math.sqrt(252)

        return {
            "campaign_id": campaign_id,
            "sessions_count": total_sessions,
            "trading_sessions_count": trading_sessions,
            "no_trade_sessions_count": no_trade_sessions,
            "failed_sessions_count": failed_sessions,
            "total_trades": total_trades,
            "cumulative_net_return": cum_return,
            "max_drawdown": max_dd,
            "annualized_sharpe": sharpe,
            "is_90_session_complete": total_sessions >= 90,
            "passes_5pct_drawdown_limit": max_dd <= 0.05,
        }
