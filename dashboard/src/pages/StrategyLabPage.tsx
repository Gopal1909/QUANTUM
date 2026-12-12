import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { Strategy } from '../types';
import { Cpu, Play, Pause, Square, AlertTriangle, CheckCircle2 } from 'lucide-react';

export const StrategyLabPage: React.FC = () => {
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const fetchStrategies = async () => {
    try {
      const res = await fetch('/api/v1/strategies/list');
      if (res.ok) {
        const data = await res.json();
        setStrategies(data.strategies || []);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    fetchStrategies();
  }, []);

  const handleAction = async (id: string, action: 'start' | 'pause' | 'stop') => {
    try {
      const res = await fetch(`/api/v1/strategies/${id}/${action}`, { method: 'POST' });
      if (res.ok) {
        setActionMessage(`Strategy ${id} successfully transitioned to ${action.toUpperCase()}`);
        fetchStrategies();
        setTimeout(() => setActionMessage(null), 4000);
      }
    } catch (err: any) {
      alert(`Action failed: ${err.message}`);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <Cpu className="w-5 h-5 text-blue-400" />
            <span>STRATEGY MANAGEMENT LAB</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Orchestrate verified paper trading quantitative strategies. All operations pass through Pre-Trade RiskGate.
          </p>
        </div>
        <Badge variant="paper">PAPER STRATEGIES ONLY</Badge>
      </div>

      {actionMessage && (
        <div className="p-3 bg-emerald-950/40 border border-emerald-800 rounded-lg text-emerald-300 font-mono text-xs flex items-center space-x-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          <span>{actionMessage}</span>
        </div>
      )}

      {/* Strategies List */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg overflow-hidden">
        <div className="p-4 border-b border-gray-800 flex items-center justify-between">
          <span className="font-mono text-xs font-semibold text-gray-300 uppercase">REGISTERED STRATEGIES</span>
          <span className="font-mono text-xs text-gray-400">{strategies.length} AVAILABLE</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs">
            <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
              <tr>
                <th className="p-3">Strategy ID / Name</th>
                <th className="p-3">Type</th>
                <th className="p-3">Version</th>
                <th className="p-3">Execution Mode</th>
                <th className="p-3">Risk Target Weight</th>
                <th className="p-3">Status</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {strategies.map((strat) => (
                <tr key={strat.id} className="hover:bg-[#161F30] transition-colors">
                  <td className="p-3">
                    <div className="font-bold text-white">{strat.name}</div>
                    <div className="text-[11px] text-gray-400">{strat.id}</div>
                  </td>
                  <td className="p-3">
                    <Badge variant="info">{strat.type}</Badge>
                  </td>
                  <td className="p-3 text-gray-300">{strat.version}</td>
                  <td className="p-3">
                    <Badge variant="paper">{strat.mode}</Badge>
                  </td>
                  <td className="p-3 text-gray-300">{(strat.target_weight * 100).toFixed(0)}% NAV</td>
                  <td className="p-3">
                    <Badge
                      variant={
                        strat.status === 'RUNNING'
                          ? 'success'
                          : strat.status === 'PAUSED'
                          ? 'warning'
                          : 'danger'
                      }
                    >
                      {strat.status}
                    </Badge>
                  </td>
                  <td className="p-3 text-right">
                    <div className="inline-flex items-center space-x-2">
                      {strat.status !== 'RUNNING' && (
                        <button
                          onClick={() => handleAction(strat.id, 'start')}
                          className="p-1.5 bg-emerald-950 hover:bg-emerald-900 border border-emerald-800 text-emerald-400 rounded"
                          title="Start Paper Strategy"
                        >
                          <Play className="w-3.5 h-3.5" />
                        </button>
                      )}
                      {strat.status === 'RUNNING' && (
                        <button
                          onClick={() => handleAction(strat.id, 'pause')}
                          className="p-1.5 bg-amber-950 hover:bg-amber-900 border border-amber-800 text-amber-400 rounded"
                          title="Pause Strategy"
                        >
                          <Pause className="w-3.5 h-3.5" />
                        </button>
                      )}
                      {strat.status !== 'STOPPED' && (
                        <button
                          onClick={() => handleAction(strat.id, 'stop')}
                          className="p-1.5 bg-rose-950 hover:bg-rose-900 border border-rose-800 text-rose-400 rounded"
                          title="Stop Strategy"
                        >
                          <Square className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
