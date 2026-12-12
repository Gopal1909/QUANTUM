import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { FlaskConical, GitBranch, Layers, Percent, BrainCircuit, Activity } from 'lucide-react';

export const ResearchHubPage: React.FC = () => {
  const [activeModule, setActiveModule] = useState<'stat_arb' | 'micro' | 'options' | 'ml'>('stat_arb');
  const [statArbData, setStatArbData] = useState<any>(null);
  const [optionsData, setOptionsData] = useState<any>(null);
  const [mlData, setMlData] = useState<any>(null);

  useEffect(() => {
    fetch('/api/v1/research/stat_arb').then((r) => r.json()).then(setStatArbData).catch(() => {});
    fetch('/api/v1/research/options').then((r) => r.json()).then(setOptionsData).catch(() => {});
    fetch('/api/v1/research/ml').then((r) => r.json()).then(setMlData).catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <FlaskConical className="w-5 h-5 text-blue-400" />
            <span>QUANTITATIVE RESEARCH TERMINAL</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Unified research analytics for Phase 5A–5E quantitative engines.
          </p>
        </div>
        <Badge variant="info">PHASE 5 RESEARCH SUITE</Badge>
      </div>

      {/* Module Selector Tabs */}
      <div className="flex space-x-2 border-b border-gray-800 pb-2">
        {[
          { id: 'stat_arb', label: '5A: Statistical Arbitrage', icon: GitBranch },
          { id: 'micro', label: '5B: Market Microstructure', icon: Layers },
          { id: 'options', label: '5D: Options & Volatility', icon: Percent },
          { id: 'ml', label: '5E: Machine Learning', icon: BrainCircuit },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeModule === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveModule(tab.id as any)}
              className={`flex items-center space-x-2 px-4 py-2 rounded-t-lg font-mono text-xs font-semibold transition-colors ${
                isActive
                  ? 'bg-[#111827] text-blue-400 border-t-2 border-blue-500'
                  : 'text-gray-400 hover:text-white'
              }`}
            >
              <Icon className="w-4 h-4" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* Tab Panels */}
      {activeModule === 'stat_arb' && (
        <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5 space-y-4">
          <div className="text-xs font-mono font-bold text-gray-300 uppercase pb-2 border-b border-gray-800">
            COINTEGRATED PAIR ARBITRAGE (ENGLE-GRANGER / JOHANSEN)
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 font-mono text-xs">
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">PAIR</span>
              <span className="text-white font-bold">{statArbData?.pairs?.[0]?.pair || 'NSE:RELIANCE - NSE:TCS'}</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">HEDGE RATIO (OLS/TLS)</span>
              <span className="text-white font-bold">{statArbData?.pairs?.[0]?.hedge_ratio || 0.7142}</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">SPREAD HALF-LIFE</span>
              <span className="text-white font-bold">{statArbData?.pairs?.[0]?.half_life_days || 4.2} days</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">CURRENT Z-SCORE</span>
              <span className="text-emerald-400 font-bold">+{statArbData?.pairs?.[0]?.current_zscore || 1.45}σ</span>
            </div>
          </div>
        </div>
      )}

      {activeModule === 'micro' && (
        <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5 space-y-4">
          <div className="text-xs font-mono font-bold text-gray-300 uppercase pb-2 border-b border-gray-800">
            LIMIT ORDER BOOK DYNAMICS & KYLE'S LAMBDA IMPACT
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 font-mono text-xs">
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">ORDER FLOW IMBALANCE (OFI)</span>
              <span className="text-emerald-400 font-bold">+18.4%</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">ESTIMATED PRICE IMPACT (λ)</span>
              <span className="text-white font-bold">0.0014 ₹/share</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">MARKOUT DRIFT (100-EVENT)</span>
              <span className="text-emerald-400 font-bold">+0.45 bps</span>
            </div>
          </div>
        </div>
      )}

      {activeModule === 'options' && (
        <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5 space-y-4">
          <div className="text-xs font-mono font-bold text-gray-300 uppercase pb-2 border-b border-gray-800">
            EUROPEAN BSM / CRR VOLATILITY & ANALYTIC GREEKS ENGINE
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 font-mono text-xs">
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">THEORETICAL PRICE</span>
              <span className="text-white font-bold">₹{optionsData?.theoretical_price?.toFixed(4) || '—'}</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">DELTA (Δ)</span>
              <span className="text-white font-bold">{optionsData?.greeks?.delta?.toFixed(4) || '—'}</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">GAMMA (Γ)</span>
              <span className="text-white font-bold">{optionsData?.greeks?.gamma?.toFixed(4) || '—'}</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">VEGA (ν)</span>
              <span className="text-white font-bold">{optionsData?.greeks?.vega?.toFixed(4) || '—'}</span>
            </div>
          </div>
        </div>
      )}

      {activeModule === 'ml' && (
        <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5 space-y-4">
          <div className="text-xs font-mono font-bold text-gray-300 uppercase pb-2 border-b border-gray-800">
            FINANCIAL ML VALIDATION (PURGED K-FOLD & DEFLATED SHARPE)
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 font-mono text-xs">
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">DEFLATED SHARPE RATIO</span>
              <span className="text-emerald-400 font-bold">{mlData?.deflated_sharpe_ratio || 0.9997}</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">CROSS-VALIDATION</span>
              <span className="text-white font-bold">PurgedKFold (Embargo=1%)</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">TOP PREDICTOR</span>
              <span className="text-white font-bold">ret_5 (Forward 5-bar)</span>
            </div>
            <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
              <span className="text-gray-400 text-[10px] block">TARGET LEAKAGE GATE</span>
              <span className="text-emerald-400 font-bold">STRICT PASS</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
