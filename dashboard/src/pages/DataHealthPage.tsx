import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { Activity, Radio, AlertTriangle, ShieldCheck } from 'lucide-react';

export const DataHealthPage: React.FC = () => {
  const [status, setStatus] = useState<any>(null);
  const [alerts, setAlerts] = useState<any[]>([]);

  const fetchData = async () => {
    try {
      const [resStatus, resAlerts] = await Promise.all([
        fetch('/api/v1/data-health/status'),
        fetch('/api/v1/data-health/alerts'),
      ]);
      if (resStatus.ok) setStatus(await resStatus.json());
      if (resAlerts.ok) {
        const d = await resAlerts.json();
        setAlerts(d.alerts || []);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 3000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <Activity className="w-5 h-5 text-blue-400" />
            <span>DATA INFRASTRUCTURE & FEED HEALTH</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Streaming feed causality, sequence gap detector, out-of-order timestamps, and crossed-book barriers.
          </p>
        </div>
        <Badge variant={status?.is_healthy ? 'success' : 'danger'}>
          {status?.feed_status || 'UNKNOWN'}
        </Badge>
      </div>

      {/* Metrics Grid */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 font-mono text-xs">
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">TOTAL EVENTS OBSERVED</span>
          <span className="text-white font-bold text-lg">{status?.message_count ?? '—'}</span>
        </div>
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">FEED QUALITY ALERTS</span>
          <span className={`font-bold text-lg ${alerts.length > 0 ? 'text-amber-400' : 'text-emerald-400'}`}>
            {status?.alerts_count ?? 0}
          </span>
        </div>
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">MAX SILENCE THRESHOLD</span>
          <span className="text-white font-bold text-lg">{status?.max_stale_seconds ?? 10}s</span>
        </div>
        <div className="bg-[#111827] p-4 rounded-lg border border-[#1F2937]">
          <span className="text-gray-400 block text-[10px]">ACTIVE CHANNELS</span>
          <span className="text-blue-400 font-bold text-lg">{status?.active_feeds?.length ?? 0}</span>
        </div>
      </div>

      {/* Alerts Table */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg overflow-hidden">
        <div className="p-4 border-b border-gray-800 flex items-center justify-between">
          <span className="font-mono text-xs font-semibold text-gray-300 uppercase">FEED QUALITY ALERTS LOG</span>
          <span className="font-mono text-xs text-gray-400">{alerts.length} RECORDED</span>
        </div>

        <div className="overflow-x-auto">
          {alerts.length === 0 ? (
            <div className="p-8 text-center font-mono text-xs text-gray-500">
              No feed quality alerts recorded. All feeds nominal and causal.
            </div>
          ) : (
            <table className="w-full text-left font-mono text-xs">
              <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
                <tr>
                  <th className="p-3">Alert Type</th>
                  <th className="p-3">Message</th>
                  <th className="p-3">Expected Seq</th>
                  <th className="p-3">Observed Seq</th>
                  <th className="p-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {alerts.map((a, idx) => (
                  <tr key={idx} className="hover:bg-[#161F30]">
                    <td className="p-3">
                      <Badge variant="warning">{a.alert_type}</Badge>
                    </td>
                    <td className="p-3 text-white">{a.message}</td>
                    <td className="p-3 text-gray-400">{a.expected_sequence ?? '—'}</td>
                    <td className="p-3 text-gray-400">{a.observed_sequence ?? '—'}</td>
                    <td className="p-3 text-gray-400 text-[11px]">{a.timestamp}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
};
