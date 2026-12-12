import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { RiskStatus } from '../types';
import { ShieldAlert, PieChart, AlertOctagon, CheckCircle2 } from 'lucide-react';

export const PortfolioRiskPage: React.FC = () => {
  const [portfolio, setPortfolio] = useState<any>(null);
  const [risk, setRisk] = useState<RiskStatus | null>(null);

  useEffect(() => {
    fetch('/api/v1/portfolio/summary')
      .then((r) => r.json())
      .then(setPortfolio)
      .catch(() => {});

    fetch('/api/v1/risk/status')
      .then((r) => r.json())
      .then(setRisk)
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <ShieldAlert className="w-5 h-5 text-blue-400" />
            <span>PORTFOLIO ALLOCATION & RISK CONTROL</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Phase 4 Portfolio Optimization & Pre-Trade RiskGate Invariants.
          </p>
        </div>
        <Badge variant={risk?.strategy_suspended ? 'danger' : 'success'}>
          {risk?.strategy_suspended ? 'TRADING SUSPENDED' : 'RISKGATE ACTIVE'}
        </Badge>
      </div>

      {/* Exposure Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 font-mono text-xs">
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">TOTAL PORTFOLIO NAV</span>
          <span className="text-white font-bold text-lg">
            ₹{portfolio?.nav?.toLocaleString('en-IN', { minimumFractionDigits: 2 }) || '—'}
          </span>
        </div>
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">AVAILABLE CASH</span>
          <span className="text-emerald-400 font-bold text-lg">
            ₹{portfolio?.cash?.toLocaleString('en-IN', { minimumFractionDigits: 2 }) || '—'}
          </span>
        </div>
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">GROSS EXPOSURE</span>
          <span className="text-white font-bold text-lg">
            {portfolio ? `${(portfolio.gross_exposure * 100).toFixed(1)}%` : '—'}
          </span>
        </div>
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">LEVERAGE LIMIT</span>
          <span className="text-blue-400 font-bold text-lg">1.0x (Long-Only)</span>
        </div>
      </div>

      {/* Allocations Table */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg overflow-hidden">
        <div className="p-4 border-b border-gray-800">
          <span className="font-mono text-xs font-semibold text-gray-300 uppercase">ASSET ALLOCATIONS</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs">
            <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
              <tr>
                <th className="p-3">Asset</th>
                <th className="p-3">Quantity</th>
                <th className="p-3">Price Mark</th>
                <th className="p-3">Notional (₹)</th>
                <th className="p-3">Portfolio Weight</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {portfolio?.allocations?.map((item: any) => (
                <tr key={item.instrument} className="hover:bg-[#161F30]">
                  <td className="p-3 font-bold text-white">{item.instrument}</td>
                  <td className="p-3 text-gray-300">{item.quantity}</td>
                  <td className="p-3 text-white">₹{item.price.toFixed(2)}</td>
                  <td className="p-3 text-gray-300">₹{item.notional.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
                  <td className="p-3 text-emerald-400 font-bold">{(item.weight * 100).toFixed(2)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Pre-Trade Risk Invariants Table */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="text-xs font-mono font-semibold text-gray-300 uppercase pb-3 border-b border-gray-800 mb-4">
          PRE-TRADE RISKGATE LIMITS
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 font-mono text-xs">
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 block text-[10px]">MAX ORDER QUANTITY</span>
            <span className="text-white font-bold">{risk?.risk_limits.max_order_quantity} shares</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 block text-[10px]">MAX ORDER NOTIONAL</span>
            <span className="text-white font-bold">₹{risk?.risk_limits.max_order_notional.toLocaleString('en-IN')}</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 block text-[10px]">MAX POSITION WEIGHT</span>
            <span className="text-white font-bold">{(risk?.risk_limits.max_position_weight || 0) * 100}% NAV</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 block text-[10px]">MAX GROSS EXPOSURE</span>
            <span className="text-white font-bold">{(risk?.risk_limits.max_gross_exposure || 0) * 100}% NAV</span>
          </div>
        </div>
      </div>
    </div>
  );
};
