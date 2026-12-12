import React, { useEffect, useState } from 'react';
import { StatCard } from '../components/StatCard';
import { Badge } from '../components/Badge';
import { OverviewData } from '../types';
import { ShieldCheck, Activity, Cpu, Database, AlertCircle } from 'lucide-react';

export const OverviewPage: React.FC = () => {
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const res = await fetch('/api/v1/dashboard/overview');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const json = await res.json();
        setData(json);
        setError(null);
      } catch (err: any) {
        setError(err.message || 'Failed to fetch overview data');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
    const interval = setInterval(fetchData, 3000);
    return () => clearInterval(interval);
  }, []);

  if (loading && !data) {
    return <div className="p-8 text-center font-mono text-xs text-gray-500">Loading institutional overview...</div>;
  }

  if (error && !data) {
    return (
      <div className="p-6 bg-rose-950/20 border border-rose-800 rounded-lg text-rose-400 font-mono text-xs">
        Failed to load canonical overview metrics: {error}
      </div>
    );
  }

  const p = data?.portfolio;
  const s = data?.strategies;
  const m = data?.market_status;
  const h = data?.system_health;

  return (
    <div className="space-y-6">
      {/* Top Banner with Isolation State */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono tracking-tight text-white flex items-center space-x-2">
            <span>INSTITUTIONAL QUANTITATIVE TERMINAL</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Phase 7 Unified Research & Real-Feed Paper Trading Engine • Timezone: {m?.timezone || 'Asia/Kolkata'}
          </p>
        </div>
        <div className="flex items-center space-x-3">
          <Badge variant="paper">PAPER TRADING ONLY</Badge>
          <Badge variant="danger">LIVE UNAVAILABLE</Badge>
        </div>
      </div>

      {/* Portfolio Financial Metrics Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Current Portfolio NAV"
          value={p ? `₹${p.current_nav.toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
          subValue={p ? `Net Return: ${((p.net_pnl / p.paper_capital) * 100).toFixed(2)}%` : undefined}
          trend={p && p.net_pnl >= 0 ? 'up' : 'down'}
        />
        <StatCard
          label="Available Paper Cash"
          value={p ? `₹${p.available_cash.toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
          subValue={p ? `Initial: ₹${p.paper_capital.toLocaleString('en-IN')}` : undefined}
        />
        <StatCard
          label="Realized P&L"
          value={p ? `₹${p.realized_pnl.toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
          subValue={p ? `Total Fees: ₹${p.total_fees.toFixed(2)}` : undefined}
          trend={p && p.realized_pnl >= 0 ? 'up' : 'down'}
        />
        <StatCard
          label="Unrealized P&L"
          value={p ? `₹${p.unrealized_pnl.toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
          subValue="Mark-to-market valuations"
          trend={p && p.unrealized_pnl >= 0 ? 'up' : 'down'}
        />
      </div>

      {/* Strategy and System Health Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Strategy Status */}
        <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
          <div className="flex items-center justify-between mb-4 pb-2 border-b border-gray-800">
            <div className="flex items-center space-x-2 font-mono text-sm font-semibold text-white">
              <Cpu className="w-4 h-4 text-blue-400" />
              <span>PAPER STRATEGIES</span>
            </div>
            <Badge variant="info">{s?.total || 0} TOTAL</Badge>
          </div>
          <div className="space-y-3 font-mono text-xs">
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Active Executing:</span>
              <span className="text-emerald-400 font-bold">{s?.active || 0}</span>
            </div>
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Paused:</span>
              <span className="text-amber-400 font-bold">{s?.paused || 0}</span>
            </div>
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Halted by Risk Engine:</span>
              <span className={`font-bold ${s?.halted ? 'text-rose-400' : 'text-gray-400'}`}>{s?.halted || 0}</span>
            </div>
          </div>
        </div>

        {/* Market Data Feed Status */}
        <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
          <div className="flex items-center justify-between mb-4 pb-2 border-b border-gray-800">
            <div className="flex items-center space-x-2 font-mono text-sm font-semibold text-white">
              <Activity className="w-4 h-4 text-emerald-400" />
              <span>MARKET DATA FEED</span>
            </div>
            <Badge variant={m?.feed_healthy ? 'success' : 'danger'}>
              {m?.feed_healthy ? 'HEALTHY' : 'STALE / ALERT'}
            </Badge>
          </div>
          <div className="space-y-3 font-mono text-xs">
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Monitored Instruments:</span>
              <span className="text-white font-semibold">{m?.monitored_instruments || 0}</span>
            </div>
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Exchange Timezone:</span>
              <span className="text-white">{m?.timezone || 'Asia/Kolkata'}</span>
            </div>
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Staleness Check:</span>
              <span className={m?.stale_feed_warning ? 'text-rose-400' : 'text-emerald-400'}>
                {m?.stale_feed_warning ? 'STALE FEED WARNING' : 'NOMINAL (<10s)'}
              </span>
            </div>
          </div>
        </div>

        {/* System Subsystem Health */}
        <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
          <div className="flex items-center justify-between mb-4 pb-2 border-b border-gray-800">
            <div className="flex items-center space-x-2 font-mono text-sm font-semibold text-white">
              <ShieldCheck className="w-4 h-4 text-purple-400" />
              <span>SYSTEM ARCHITECTURE</span>
            </div>
            <Badge variant="neutral">VERIFIED</Badge>
          </div>
          <div className="space-y-3 font-mono text-xs">
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Paper Broker:</span>
              <span className="text-emerald-400 font-bold">{h?.paper_broker_status || 'ONLINE'}</span>
            </div>
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Reconciliation Engine:</span>
              <span className="text-emerald-400 font-bold">{h?.reconciliation_status || 'VERIFIED'}</span>
            </div>
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Pre-Trade RiskGate:</span>
              <span className="text-emerald-400 font-bold">{h?.risk_engine_status || 'ACTIVE'}</span>
            </div>
            <div className="flex justify-between items-center py-1">
              <span className="text-gray-400">Live Execution Pathway:</span>
              <span className="text-rose-400 font-bold">STRUCTURALLY UNAVAILABLE</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
