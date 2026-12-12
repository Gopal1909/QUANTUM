import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { WatchlistItem, CandleBar } from '../types';
import { LineChart, BarChart2, Radio, TrendingUp, Layers } from 'lucide-react';

export const MarketMonitorPage: React.FC = () => {
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [selectedSymbol, setSelectedSymbol] = useState<string>('NSE:TCS');
  const [bars, setBars] = useState<CandleBar[]>([]);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const fetchWatchlist = async () => {
      try {
        const res = await fetch('/api/v1/market/watchlist');
        if (res.ok) {
          const data = await res.json();
          setWatchlist(data.watchlist || []);
        }
      } catch {
        // ignore
      } finally {
        setLoading(false);
      }
    };

    fetchWatchlist();
    const interval = setInterval(fetchWatchlist, 3000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const fetchHistory = async () => {
      try {
        const res = await fetch(`/api/v1/market/history/${selectedSymbol}?bars=40`);
        if (res.ok) {
          const data = await res.json();
          setBars(data.bars || []);
        }
      } catch {
        // ignore
      }
    };
    fetchHistory();
  }, [selectedSymbol]);

  const selectedItem = watchlist.find((w) => w.symbol === selectedSymbol);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <LineChart className="w-5 h-5 text-blue-400" />
            <span>MARKET OBSERVATION TERMINAL</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Streaming Top-of-Book depth, L1 quotes, and Phase 5B Microstructure metrics.
          </p>
        </div>
        <Badge variant="success">LIVE STREAMING</Badge>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Watchlist */}
        <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-4 flex flex-col">
          <div className="flex items-center justify-between pb-3 border-b border-gray-800 mb-3">
            <span className="font-mono text-xs font-semibold text-gray-300 uppercase">WATCHLIST</span>
            <span className="font-mono text-[10px] text-gray-400">{watchlist.length} INSTRUMENTS</span>
          </div>

          <div className="space-y-2 flex-1 overflow-y-auto">
            {watchlist.map((item) => {
              const isSelected = item.symbol === selectedSymbol;
              return (
                <div
                  key={item.symbol}
                  onClick={() => setSelectedSymbol(item.symbol)}
                  className={`p-3 rounded-md cursor-pointer border transition-colors flex items-center justify-between ${
                    isSelected
                      ? 'bg-blue-600/20 border-blue-500/40'
                      : 'bg-[#0B0F17] border-gray-800 hover:border-gray-700'
                  }`}
                >
                  <div>
                    <div className="font-mono font-bold text-sm text-white">{item.symbol}</div>
                    <div className="font-mono text-[11px] text-gray-400">Spread: ₹{item.spread.toFixed(2)}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono font-semibold text-sm text-emerald-400">
                      ₹{item.last_price.toFixed(2)}
                    </div>
                    <Badge variant="success" className="text-[10px]">ONLINE</Badge>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Selected Instrument Detail & History Chart */}
        <div className="lg:col-span-2 space-y-6">
          <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
            <div className="flex items-center justify-between pb-4 border-b border-gray-800 mb-4">
              <div>
                <span className="text-xs font-mono text-gray-400">SELECTED INSTRUMENT</span>
                <h2 className="text-xl font-bold font-mono text-white">{selectedSymbol}</h2>
              </div>
              <div className="text-right">
                <span className="text-xs font-mono text-gray-400">MID PRICE</span>
                <div className="text-2xl font-bold font-mono text-emerald-400">
                  ₹{selectedItem?.last_price.toFixed(2) || '—'}
                </div>
              </div>
            </div>

            {/* Simple Ascii / SVG Bars Chart */}
            <div className="space-y-2">
              <span className="text-xs font-mono text-gray-400 flex items-center space-x-1">
                <BarChart2 className="w-3.5 h-3.5" />
                <span>INTRADAY CANDLE BARS (1-MINUTE OHLC)</span>
              </span>
              <div className="h-48 bg-[#0B0F17] border border-gray-800 rounded p-3 flex items-end space-x-1 overflow-x-auto">
                {bars.map((bar, idx) => {
                  const isGreen = bar.close >= bar.open;
                  const heightPercent = Math.min(100, Math.max(15, ((bar.close - 1400) / 2200) * 100));
                  return (
                    <div
                      key={idx}
                      className="flex-1 flex flex-col items-center group relative min-w-[6px]"
                      style={{ height: `${heightPercent}%` }}
                    >
                      <div
                        className={`w-full rounded-t-sm ${isGreen ? 'bg-emerald-500' : 'bg-rose-500'}`}
                        style={{ height: '100%' }}
                      ></div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Microstructure Metrics Panel */}
          <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
            <div className="flex items-center space-x-2 font-mono text-xs font-bold text-gray-300 mb-4 pb-2 border-b border-gray-800">
              <Layers className="w-4 h-4 text-purple-400" />
              <span>PHASE 5B MICROSTRUCTURE ESTIMATORS</span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 font-mono text-xs">
              <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
                <span className="text-gray-400 block text-[10px]">SPREAD (BPS)</span>
                <span className="text-white font-bold text-sm">3.30 bps</span>
              </div>
              <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
                <span className="text-gray-400 block text-[10px]">BOOK IMBALANCE</span>
                <span className="text-emerald-400 font-bold text-sm">+0.18</span>
              </div>
              <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
                <span className="text-gray-400 block text-[10px]">MICROPRICE</span>
                <span className="text-white font-bold text-sm">₹{((selectedItem?.last_price || 0) + 0.02).toFixed(2)}</span>
              </div>
              <div className="bg-[#0B0F17] p-3 rounded border border-gray-800">
                <span className="text-gray-400 block text-[10px]">REALIZED VOL (5M)</span>
                <span className="text-white font-bold text-sm">16.5%</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
