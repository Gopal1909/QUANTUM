"""Unit tests for Prospective Paper Trading Campaign Manager and Daily Audit Ledger."""

from datetime import date
from decimal import Decimal

import pytest

from quantum.paper.campaign import (
    CampaignConfig,
    PaperCampaignManager,
    SessionAuditRecord,
)


def test_campaign_manager_creates_immutable_campaign_and_persists(tmp_path):
    mgr = PaperCampaignManager(tmp_path)

    cfg = CampaignConfig(
        campaign_id="CAMP:STAT_ARB:001",
        strategy_id="STAT_ARB_PAIR_RELIANCE_TCS",
        strategy_code_version="v1.0.0",
        dataset_provenance="DATA:NSE:SYNTHETIC:2026",
        market_data_provider="MockStreamingProvider",
        start_date=date(2026, 1, 1),
        evaluation_end_date=date(2026, 4, 1),
        initial_simulated_capital=Decimal("500000"),
        cost_schedule_version="v1_schedule",
        risk_policy_id="STRICT_LONG_ONLY_v1",
        trading_calendar="NSE_EQUITY_2026",
        parameters={"zscore_entry": 2.0, "half_life_cap": 10.0},
    )

    created = mgr.create_campaign(cfg)
    assert created.campaign_id == "CAMP:STAT_ARB:001"
    assert created.config_hash is not None

    # Enforce immutability: Re-creating same campaign_id fails
    with pytest.raises(ValueError, match="already exists"):
        mgr.create_campaign(cfg)


def test_campaign_manager_records_sessions_including_no_trades_and_fails(tmp_path):
    mgr = PaperCampaignManager(tmp_path)
    cfg = CampaignConfig(
        campaign_id="CAMP:ML:001",
        strategy_id="ML_MOMENTUM_5BAR",
        strategy_code_version="v1.0.0",
        dataset_provenance="DATA:NSE:SYNTHETIC:2026",
        market_data_provider="MockStreamingProvider",
        start_date=date(2026, 1, 1),
        evaluation_end_date=date(2026, 4, 1),
        initial_simulated_capital=Decimal("500000"),
        cost_schedule_version="v1_schedule",
        risk_policy_id="STRICT_LONG_ONLY_v1",
        trading_calendar="NSE_EQUITY_2026",
    )
    mgr.create_campaign(cfg)

    # Session 1: Trading activity
    s1 = SessionAuditRecord(
        session_id="SESS:001",
        session_date=date(2026, 1, 2),
        status="COMPLETED",
        nav=Decimal("502500"),
        cash=Decimal("450000"),
        positions={"NSE:TCS": 15},
        realized_pnl=Decimal("1500"),
        unrealized_pnl=Decimal("1000"),
        gross_return=0.0055,
        net_return=0.0050,
        fees=Decimal("250"),
        slippage_bps=1.2,
        turnover=Decimal("52500"),
        exposure_gross=0.105,
        exposure_net=0.105,
        drawdown=0.0,
        trade_count=2,
        feed_quality_alerts=0,
        is_reconciled=True,
    )
    mgr.record_session("CAMP:ML:001", s1)

    # Session 2: No-trade session (must be captured, never omitted)
    s2 = SessionAuditRecord(
        session_id="SESS:002",
        session_date=date(2026, 1, 3),
        status="NO_TRADES",
        nav=Decimal("502500"),
        cash=Decimal("450000"),
        positions={"NSE:TCS": 15},
        realized_pnl=Decimal("0"),
        unrealized_pnl=Decimal("0"),
        gross_return=0.0,
        net_return=0.0,
        fees=Decimal("0"),
        slippage_bps=0.0,
        turnover=Decimal("0"),
        exposure_gross=0.105,
        exposure_net=0.105,
        drawdown=0.0,
        trade_count=0,
        feed_quality_alerts=0,
        is_reconciled=True,
    )
    mgr.record_session("CAMP:ML:001", s2)

    # Summary evaluation
    summary = mgr.get_campaign_summary("CAMP:ML:001")
    assert summary["sessions_count"] == 2
    assert summary["trading_sessions_count"] == 1
    assert summary["no_trade_sessions_count"] == 1
    assert summary["total_trades"] == 2
    assert summary["is_90_session_complete"] is False  # 2 < 90
    assert summary["max_drawdown"] <= 0.05
