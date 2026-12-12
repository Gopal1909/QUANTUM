import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { BacktestRun } from '../types';
import { History, TrendingUp, TrendingDown, Percent, Award } from 'lucide-react';

export const BacktestingPage: React.FC = () => {
  const [runs, setRuns] = useState<BacktestRun[]>([]);
  const [selectedRun, setSelectedRun] = useState<string>('BT:MOM:2026:01');
  const [runDetails, setRunDetails] = useState<any>(null);

  useEffect(() => {
    fetch('/api/v1/backtests/runs')
      .then((r) => r.json())
      .then((d) => setRuns(d.runs || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (selectedRun) {
      fetch(`/api/v1/backtests/runs/${selectedRun}`)
        .then((r) => r.json())
        .then(setRunDetails)
        .catch(() => {});
    }
  }, [selectedRun]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <History className="w-5 h-5 text-blue-400" />
            <span>EVENT-DRIVEN BACKTESTING TERMINAL</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Phase 3 Event-Driven Simulator with full Indian regulatory transaction cost schedules (STT, Stamp Duty, GST, Exchange charges).
          </p>
        </div>
        <Badge variant="info">HISTORICAL SIMULATION</Badge>
      </div>

      {/* Backtest Runs Table */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg overflow-hidden">
        <div className="p-4 border-b border-gray-800 flex items-center justify-between">
          <span className="font-mono text-xs font-semibold text-gray-300 uppercase">BACKTEST RUNS</span>
          <span className="font-mono text-xs text-gray-400">{runs.length} RECORDED</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs">
            <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
              <tr>
                <th className="p-3">Run ID</th>
                <th className="p-3">Strategy</th>
                <th className="p-3">Universe</th>
                <th className="p-3">Sharpe Ratio</th>
                <th className="p-3">Max Drawdown</th>
                <th className="p-3">Win Rate</th>
                <th className="p-3">Total Return</th>
                <th className="p-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {runs.map((r) => {
                const isSelected = r.run_id === selectedRun;
                return (
                  <tr
                    key={r.run_id}
                    onClick={() => setSelectedRun(r.run_id)}
                    className={`cursor-pointer transition-colors ${
                      isSelected ? 'bg-blue-600/20' : 'hover:bg-[#161F30]'
                    }`}
                  >
                    <td className="p-3 font-bold text-white">{r.run_id}</td>
                    <td className="p-3 text-gray-300">{r.strategy}</td>
                    <td className="p-3 text-gray-400">{r.universe}</td>
                    <td className="p-3 text-emerald-400 font-bold">{r.sharpe_ratio.toFixed(2)}</td>
                    <td className="p-3 text-rose-400 font-bold">-{(r.max_drawdown * 100).toFixed(1)}%</td>
                    <td className="p-3 text-gray-300">{(r.win_rate * 100).toFixed(1)}%</td>
                    <td className="p-3 text-emerald-400 font-bold">+{(r.total_return * 100).toFixed(1)}%</td>
                    <td className="p-3">
                      <Badge variant="success">{r.status}</Badge>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Equity Curve Visualizer */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="flex items-center justify-between pb-3 border-b border-gray-800 mb-4">
          <span className="font-mono text-xs font-semibold text-gray-300 uppercase">
            CUMULATIVE EQUITY CURVE — {selectedRun}
          </span>
          <span className="font-mono text-xs text-emerald-400">+24.5% NET OF COSTS</span>
        </div>

        <div className="h-40 bg-[#0B0F17] border border-gray-800 rounded p-3 flex items-end space-x-1.5">
          {runDetails?.equity_curve?.map((pt: any, idx: number) => {
            const h = Math.min(100, Math.max(10, ((pt.equity - 95000) / 30000) * 100));
            return (
              <div key={idx} className="flex-1 flex flex-col items-center min-w-[4px]" style={{ height: `${h}%` }}>
                <div className="w-full bg-blue-500 rounded-t-sm" style={{ height: '100%' }}></div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
