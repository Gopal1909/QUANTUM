import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import React from 'react';
import App from './App';

describe('Phase 8H: Dashboard Quality Assurance & End-to-End Page Navigation', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn((url: string) => {
      let data: any = {};
      if (url.includes('/dashboard/overview')) {
        data = {
          portfolio: {
            paper_capital: 500000,
            available_cash: 500000,
            current_nav: 500000,
            realized_pnl: 0,
            unrealized_pnl: 0,
            net_pnl: 0,
            total_fees: 0,
            currency: 'INR',
          },
          strategies: { total: 3, active: 2, paused: 1, halted: 0 },
          market_status: { monitored_instruments: 4, feed_healthy: true, timezone: 'Asia/Kolkata' },
          system_health: { paper_broker_status: 'ONLINE', reconciliation_status: 'VERIFIED' },
          live_execution: 'UNAVAILABLE',
        };
      } else if (url.includes('/market/watchlist')) {
        data = { watchlist: [{ symbol: 'NSE:TCS', last_price: 3500.0, spread: 0.1, status: 'ONLINE' }] };
      } else if (url.includes('/strategies/list')) {
        data = { strategies: [{ id: 'S1', name: 'Stat Arb', type: 'STAT_ARB', version: '1.0', status: 'RUNNING', mode: 'PAPER', target_weight: 0.25 }] };
      } else if (url.includes('/paper/orders')) {
        data = { orders: [] };
      } else if (url.includes('/paper/fills')) {
        data = { fills: [] };
      } else if (url.includes('/research/stat_arb')) {
        data = { pairs: [] };
      } else if (url.includes('/backtests/runs')) {
        data = { runs: [] };
      } else if (url.includes('/portfolio/summary')) {
        data = { nav: 500000, cash: 500000, allocations: [] };
      } else if (url.includes('/risk/status')) {
        data = { strategy_suspended: false, risk_limits: { max_order_quantity: 100 } };
      } else if (url.includes('/options/price')) {
        data = { theoretical_price: 10.5, greeks: { delta: 0.5 } };
      } else if (url.includes('/options/surface')) {
        data = { strikes: [100], surface: [] };
      } else if (url.includes('/ml/models')) {
        data = { models: [] };
      } else if (url.includes('/ml/drift')) {
        data = { status: 'NO_DRIFT', p_values: {} };
      } else if (url.includes('/data-health/status')) {
        data = { feed_status: 'CONNECTED', is_healthy: true, message_count: 100 };
      } else if (url.includes('/data-health/alerts')) {
        data = { alerts: [] };
      } else if (url.includes('/experiments/list')) {
        data = { experiments: [] };
      } else if (url.includes('/audit/logs')) {
        data = { logs: [] };
      }

      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(data),
      });
    }));
  });

  it('renders and allows navigation across all 14 institutional pages', async () => {
    render(<App />);

    // 1. Overview
    await waitFor(() => {
      expect(screen.getByText('INSTITUTIONAL QUANTITATIVE TERMINAL')).toBeDefined();
    });

    // 2. Market Monitor
    fireEvent.click(screen.getByText('Market Monitor'));
    expect(screen.getByText('MARKET OBSERVATION TERMINAL')).toBeDefined();

    // 3. Strategy Lab
    fireEvent.click(screen.getByText('Strategy Lab'));
    expect(screen.getByText('STRATEGY MANAGEMENT LAB')).toBeDefined();

    // 4. Paper Terminal
    fireEvent.click(screen.getByText('Paper Terminal'));
    expect(screen.getByText('PAPER TRADING EXECUTION TERMINAL')).toBeDefined();

    // 5. Research Hub
    fireEvent.click(screen.getByText('Research Hub'));
    expect(screen.getByText('QUANTITATIVE RESEARCH TERMINAL')).toBeDefined();

    // 6. Backtesting
    fireEvent.click(screen.getByText('Backtesting'));
    expect(screen.getByText('EVENT-DRIVEN BACKTESTING TERMINAL')).toBeDefined();

    // 7. Portfolio & Risk
    fireEvent.click(screen.getByText('Portfolio & Risk'));
    expect(screen.getByText('PORTFOLIO ALLOCATION & RISK CONTROL')).toBeDefined();

    // 8. Market Making
    fireEvent.click(screen.getByText('Market Making'));
    expect(screen.getByText('MARKET MAKING RESEARCH TERMINAL')).toBeDefined();

    // 9. Options Analytics
    fireEvent.click(screen.getByText('Options Analytics'));
    expect(screen.getByText('OPTIONS PRICING & VOLATILITY ANALYTICS')).toBeDefined();

    // 10. ML Model Registry
    fireEvent.click(screen.getByText('ML Model Registry'));
    expect(screen.getByText('QUANTITATIVE ML MODEL REGISTRY & DRIFT MONITOR')).toBeDefined();

    // 11. Data Infrastructure
    fireEvent.click(screen.getByText('Data Infrastructure'));
    expect(screen.getByText('DATA INFRASTRUCTURE & FEED HEALTH')).toBeDefined();

    // 12. Experiment Tracker
    fireEvent.click(screen.getByText('Experiment Tracker'));
    expect(screen.getByText('RESEARCH EXPERIMENT TRACKER')).toBeDefined();

    // 13. Audit Logs
    fireEvent.click(screen.getByText('Audit Logs'));
    expect(screen.getByText('IMMUTABLE SYSTEM AUDIT TRAIL')).toBeDefined();

    // 14. Settings
    fireEvent.click(screen.getByText('Settings'));
    expect(screen.getByText('TERMINAL SETTINGS & ISOLATION CONFIGURATION')).toBeDefined();
  });

  it('verifies emergency kill switch modal interaction', () => {
    render(<App />);

    const killButtons = screen.getAllByText('KILL SWITCH');
    fireEvent.click(killButtons[0]);

    // Modal appears
    expect(screen.getByText('EMERGENCY KILL SWITCH')).toBeDefined();
    expect(screen.getByText('CONFIRM HALT')).toBeDefined();

    // Cancel closes modal
    fireEvent.click(screen.getByText('Cancel'));
    expect(screen.queryByText('CONFIRM HALT')).toBeNull();
  });
});
