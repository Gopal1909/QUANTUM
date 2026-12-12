import React from 'react';
import { Badge } from '../components/Badge';
import { Layers, ArrowRightLeft, ShieldCheck } from 'lucide-react';

export const MarketMakingPage: React.FC = () => {
  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <Layers className="w-5 h-5 text-blue-400" />
            <span>MARKET MAKING RESEARCH TERMINAL</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Phase 5C Avellaneda-Stoikov inventory reservation, queue-position estimation, and markout analytics.
          </p>
        </div>
        <Badge variant="paper">SIMULATION ONLY</Badge>
      </div>

      {/* Quoting Monitor */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 font-mono text-xs">
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">THEORETICAL FAIR VALUE</span>
          <span className="text-white font-bold text-lg">₹1,500.25</span>
        </div>
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">CURRENT INVENTORY (q)</span>
          <span className="text-blue-400 font-bold text-lg">+12 shares</span>
        </div>
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">INVENTORY SKEW (δ)</span>
          <span className="text-amber-400 font-bold text-lg">-0.15 ₹</span>
        </div>
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">FILL RATIO</span>
          <span className="text-emerald-400 font-bold text-lg">42.8%</span>
        </div>
      </div>

      {/* Quoting Ladder Display */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="text-xs font-mono font-semibold text-gray-300 uppercase pb-3 border-b border-gray-800 mb-4">
          AVELLANEDA-STOIKOV QUOTE LADDER (NSE:INFY)
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 font-mono text-xs">
          <div className="bg-[#0B0F17] p-4 rounded border border-emerald-900/60">
            <span className="text-emerald-400 font-bold block mb-2">SIMULATED BID QUOTE</span>
            <div className="text-2xl font-bold text-white mb-2">₹1,499.85</div>
            <div className="text-gray-400 space-y-1 text-[11px]">
              <div>Quote Distance: 4.0 ticks</div>
              <div>Estimated Queue Priority: 85% ahead</div>
              <div>Quote Size: 25 shares</div>
            </div>
          </div>

          <div className="bg-[#0B0F17] p-4 rounded border border-rose-900/60">
            <span className="text-rose-400 font-bold block mb-2">SIMULATED ASK QUOTE</span>
            <div className="text-2xl font-bold text-white mb-2">₹1,500.65</div>
            <div className="text-gray-400 space-y-1 text-[11px]">
              <div>Quote Distance: 4.0 ticks</div>
              <div>Estimated Queue Priority: 70% ahead</div>
              <div>Quote Size: 25 shares</div>
            </div>
          </div>
        </div>
      </div>

      {/* Markout Analysis */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="text-xs font-mono font-semibold text-gray-300 uppercase pb-3 border-b border-gray-800 mb-3">
          POST-FILL ADVERSE SELECTION & MARKOUT DRIFT
        </div>
        <div className="grid grid-cols-3 gap-4 font-mono text-xs">
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 text-[10px] block">10-EVENT MARKOUT</span>
            <span className="text-emerald-400 font-bold">+0.12 bps</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 text-[10px] block">50-EVENT MARKOUT</span>
            <span className="text-emerald-400 font-bold">+0.28 bps</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 text-[10px] block">SPREAD CAPTURE EFFICIENCY</span>
            <span className="text-white font-bold">68.4%</span>
          </div>
        </div>
      </div>
    </div>
  );
};
