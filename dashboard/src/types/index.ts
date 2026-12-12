export interface PortfolioSummary {
  paper_capital: number;
  available_cash: number;
  current_nav: number;
  realized_pnl: number;
  unrealized_pnl: number;
  net_pnl: number;
  total_fees: number;
  currency: string;
}

export interface MarketStatus {
  monitored_instruments: number;
  feed_healthy: boolean;
  last_event_time: string;
  stale_feed_warning: boolean;
  timezone: string;
}

export interface SystemHealth {
  paper_broker_status: string;
  reconciliation_status: string;
  risk_engine_status: string;
  backend_status: string;
  websocket_status: string;
}

export interface OverviewData {
  portfolio: PortfolioSummary;
  strategies: {
    total: number;
    active: number;
    paused: number;
    halted: number;
  };
  market_status: MarketStatus;
  system_health: SystemHealth;
  live_execution: string;
  evidence_class: string;
}

export interface WatchlistItem {
  symbol: string;
  last_price: number;
  spread: number;
  status: string;
}

export interface CandleBar {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface Strategy {
  id: string;
  name: string;
  type: string;
  version: string;
  status: 'RUNNING' | 'PAUSED' | 'STOPPED';
  mode: string;
  target_weight: number;
}

export interface PaperOrder {
  paper_order_id: string;
  client_order_id: string;
  strategy: string;
  instrument: string;
  side: string;
  quantity: number;
  filled_quantity: number;
  remaining_quantity: number;
  status: string;
  submission_time: string;
  total_fees: number;
  rejection_reason?: string | null;
}

export interface PaperFill {
  fill_id: string;
  paper_order_id: string;
  instrument: string;
  side: string;
  quantity: number;
  fill_price: number;
  fee: number;
  fill_ts: string;
  execution_policy: string;
}

export interface RiskStatus {
  strategy_suspended: boolean;
  suspension_reason?: string | null;
  feed_healthy: boolean;
  risk_limits: {
    max_order_quantity: number;
    max_order_notional: number;
    max_position_weight: number;
    max_gross_exposure: number;
  };
  open_orders: number;
  positions: Record<string, number>;
}

export interface AuditLog {
  timestamp: string;
  category: string;
  action: string;
  details: string;
}

export interface BacktestRun {
  run_id: string;
  strategy: string;
  universe: string;
  sharpe_ratio: number;
  max_drawdown: number;
  win_rate: number;
  total_return: number;
  status: string;
}
