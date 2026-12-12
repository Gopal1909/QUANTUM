import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { AuditLog } from '../types';
import { ScrollText, Search, ShieldCheck } from 'lucide-react';

export const AuditLogsPage: React.FC = () => {
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [filter, setFilter] = useState<string>('ALL');
  const [search, setSearch] = useState<string>('');

  const fetchLogs = async () => {
    try {
      const res = await fetch('/api/v1/audit/logs');
      if (res.ok) {
        const d = await res.json();
        setLogs(d.logs || []);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    fetchLogs();
    const interval = setInterval(fetchLogs, 3000);
    return () => clearInterval(interval);
  }, []);

  const filteredLogs = logs.filter((log) => {
    const matchesFilter = filter === 'ALL' || log.category === filter;
    const matchesSearch =
      search === '' ||
      log.action.toLowerCase().includes(search.toLowerCase()) ||
      log.details.toLowerCase().includes(search.toLowerCase());
    return matchesFilter && matchesSearch;
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <ScrollText className="w-5 h-5 text-blue-400" />
            <span>IMMUTABLE SYSTEM AUDIT TRAIL</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Cryptographic, time-sequenced system actions, order transmissions, risk halts, and state transitions.
          </p>
        </div>
        <Badge variant="neutral">APPEND-ONLY LEDGER</Badge>
      </div>

      {/* Filter / Search Bar */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-4 flex flex-col md:flex-row items-center justify-between gap-4 font-mono text-xs">
        <div className="flex items-center space-x-2">
          <span className="text-gray-400">CATEGORY:</span>
          {['ALL', 'SYSTEM', 'STRATEGY', 'PAPER_TRADING', 'RISK'].map((cat) => (
            <button
              key={cat}
              onClick={() => setFilter(cat)}
              className={`px-3 py-1 rounded transition-colors ${
                filter === cat ? 'bg-blue-600 text-white font-bold' : 'bg-[#0B0F17] text-gray-400 hover:text-white'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>

        <div className="relative w-full md:w-64">
          <Search className="w-3.5 h-3.5 text-gray-400 absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search audit details..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-[#0B0F17] border border-gray-800 rounded pl-9 pr-3 py-1.5 text-white placeholder-gray-500 text-xs focus:outline-none focus:border-blue-500"
          />
        </div>
      </div>

      {/* Logs Table */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs">
            <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
              <tr>
                <th className="p-3">Timestamp (UTC)</th>
                <th className="p-3">Category</th>
                <th className="p-3">Action</th>
                <th className="p-3">Audit Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {filteredLogs.map((l, idx) => (
                <tr key={idx} className="hover:bg-[#161F30]">
                  <td className="p-3 text-gray-400 text-[11px] whitespace-nowrap">{l.timestamp}</td>
                  <td className="p-3">
                    <Badge
                      variant={
                        l.category === 'RISK'
                          ? 'danger'
                          : l.category === 'STRATEGY'
                          ? 'info'
                          : l.category === 'PAPER_TRADING'
                          ? 'paper'
                          : 'neutral'
                      }
                    >
                      {l.category}
                    </Badge>
                  </td>
                  <td className="p-3 font-bold text-white">{l.action}</td>
                  <td className="p-3 text-gray-300">{l.details}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
