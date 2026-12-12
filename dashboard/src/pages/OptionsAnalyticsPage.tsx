import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { Percent, Calculator, Grid, Activity } from 'lucide-react';

export const OptionsAnalyticsPage: React.FC = () => {
  const [spot, setSpot] = useState<number>(100.0);
  const [strike, setStrike] = useState<number>(100.0);
  const [ttm, setTtm] = useState<number>(0.25);
  const [rate, setRate] = useState<number>(0.05);
  const [vol, setVol] = useState<number>(0.20);
  const [isCall, setIsCall] = useState<boolean>(true);
  const [pricingResult, setPricingResult] = useState<any>(null);
  const [surfaceData, setSurfaceData] = useState<any>(null);

  const calculate = async () => {
    try {
      const res = await fetch('/api/v1/options/price', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          spot: Number(spot),
          strike: Number(strike),
          time_to_maturity: Number(ttm),
          rate: Number(rate),
          volatility: Number(vol),
          is_call: isCall,
        }),
      });
      if (res.ok) {
        const d = await res.json();
        setPricingResult(d);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    calculate();
    fetch('/api/v1/options/surface')
      .then((r) => r.json())
      .then(setSurfaceData)
      .catch(() => {});
  }, [spot, strike, ttm, rate, vol, isCall]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <Percent className="w-5 h-5 text-blue-400" />
            <span>OPTIONS PRICING & VOLATILITY ANALYTICS</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Phase 5D Black-Scholes-Merton, Cox-Ross-Rubinstein binomial trees, analytic Greeks, and volatility surfaces.
          </p>
        </div>
        <Badge variant="info">PHASE 5D DERIVATIVES</Badge>
      </div>

      {/* Pricing Calculator */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="text-xs font-mono font-semibold text-gray-300 uppercase pb-3 border-b border-gray-800 mb-4 flex items-center space-x-2">
          <Calculator className="w-4 h-4 text-blue-400" />
          <span>ANALYTICAL BSM PRICING & GREEKS CALCULATOR</span>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-6 gap-4 font-mono text-xs mb-6">
          <div>
            <label className="block text-gray-400 mb-1">SPOT PRICE (S)</label>
            <input
              type="number"
              step="0.5"
              value={spot}
              onChange={(e) => setSpot(Number(e.target.value))}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            />
          </div>
          <div>
            <label className="block text-gray-400 mb-1">STRIKE (K)</label>
            <input
              type="number"
              step="0.5"
              value={strike}
              onChange={(e) => setStrike(Number(e.target.value))}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            />
          </div>
          <div>
            <label className="block text-gray-400 mb-1">TIME (YEARS)</label>
            <input
              type="number"
              step="0.05"
              value={ttm}
              onChange={(e) => setTtm(Number(e.target.value))}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            />
          </div>
          <div>
            <label className="block text-gray-400 mb-1">RATE (r)</label>
            <input
              type="number"
              step="0.01"
              value={rate}
              onChange={(e) => setRate(Number(e.target.value))}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            />
          </div>
          <div>
            <label className="block text-gray-400 mb-1">VOLATILITY (σ)</label>
            <input
              type="number"
              step="0.01"
              value={vol}
              onChange={(e) => setVol(Number(e.target.value))}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            />
          </div>
          <div>
            <label className="block text-gray-400 mb-1">TYPE</label>
            <select
              value={isCall ? 'CALL' : 'PUT'}
              onChange={(e) => setIsCall(e.target.value === 'CALL')}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            >
              <option value="CALL">CALL</option>
              <option value="PUT">PUT</option>
            </select>
          </div>
        </div>

        {/* Pricing & Greeks Results Grid */}
        <div className="grid grid-cols-2 md:grid-cols-6 gap-4 font-mono text-xs">
          <div className="bg-[#0B0F17] p-3 rounded border border-blue-900/40">
            <span className="text-gray-400 text-[10px] block">THEORETICAL PRICE</span>
            <span className="text-white font-bold text-base">₹{pricingResult?.theoretical_price?.toFixed(4) || '—'}</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 text-[10px] block">DELTA (Δ)</span>
            <span className="text-emerald-400 font-bold text-base">{pricingResult?.greeks?.delta?.toFixed(4) || '—'}</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 text-[10px] block">GAMMA (Γ)</span>
            <span className="text-white font-bold text-base">{pricingResult?.greeks?.gamma?.toFixed(4) || '—'}</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 text-[10px] block">THETA (Θ)</span>
            <span className="text-rose-400 font-bold text-base">{pricingResult?.greeks?.theta?.toFixed(4) || '—'}</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 text-[10px] block">VEGA (ν)</span>
            <span className="text-white font-bold text-base">{pricingResult?.greeks?.vega?.toFixed(4) || '—'}</span>
          </div>
          <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
            <span className="text-gray-400 text-[10px] block">RHO (ρ)</span>
            <span className="text-white font-bold text-base">{pricingResult?.greeks?.rho?.toFixed(4) || '—'}</span>
          </div>
        </div>
      </div>

      {/* Volatility Surface Grid */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="text-xs font-mono font-semibold text-gray-300 uppercase pb-3 border-b border-gray-800 mb-4 flex items-center space-x-2">
          <Grid className="w-4 h-4 text-purple-400" />
          <span>IMPLIED VOLATILITY SURFACE (SMILE / TERM STRUCTURE)</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs">
            <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
              <tr>
                <th className="p-3">Maturity (Years)</th>
                {surfaceData?.strikes?.map((k: number) => (
                  <th key={k} className="p-3 text-right">K = {k}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {surfaceData?.surface?.map((row: any) => (
                <tr key={row.maturity} className="hover:bg-[#161F30]">
                  <td className="p-3 font-bold text-white">{row.maturity}y</td>
                  {row.ivs?.map((iv: number, idx: number) => (
                    <td key={idx} className="p-3 text-right text-emerald-400 font-semibold">
                      {(iv * 100).toFixed(1)}%
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
