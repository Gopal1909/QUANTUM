import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { ListTree, Database, Code, CheckCircle } from 'lucide-react';

export const ExperimentTrackerPage: React.FC = () => {
  const [experiments, setExperiments] = useState<any[]>([]);

  useEffect(() => {
    fetch('/api/v1/experiments/list')
      .then((r) => r.json())
      .then((d) => setExperiments(d.experiments || []))
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <ListTree className="w-5 h-5 text-blue-400" />
            <span>RESEARCH EXPERIMENT TRACKER</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Immutable SQLite Experiment Repository. Tracking parameters, code version, random seeds, and holdout results.
          </p>
        </div>
        <Badge variant="info">REPRODUCIBLE RESEARCH</Badge>
      </div>

      {/* Experiments Table */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg overflow-hidden">
        <div className="p-4 border-b border-gray-800 flex items-center justify-between">
          <span className="font-mono text-xs font-semibold text-gray-300 uppercase">PERSISTED RUNS</span>
          <span className="font-mono text-xs text-gray-400">{experiments.length} EXPERIMENTS</span>
        </div>

        <div className="overflow-x-auto">
          {experiments.length === 0 ? (
            <div className="p-8 text-center font-mono text-xs text-gray-500">
              No historical experiments found in sqlite tracking database.
            </div>
          ) : (
            <table className="w-full text-left font-mono text-xs">
              <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
                <tr>
                  <th className="p-3">Run ID</th>
                  <th className="p-3">Strategy Name</th>
                  <th className="p-3">Code Version</th>
                  <th className="p-3">Dataset Version</th>
                  <th className="p-3">Timestamp</th>
                  <th className="p-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {experiments.map((exp) => (
                  <tr key={exp.run_id} className="hover:bg-[#161F30]">
                    <td className="p-3 font-bold text-white">{exp.run_id}</td>
                    <td className="p-3 text-gray-300">{exp.strategy_name}</td>
                    <td className="p-3 text-gray-400">{exp.code_version}</td>
                    <td className="p-3 text-gray-400">{exp.dataset_version}</td>
                    <td className="p-3 text-gray-400 text-[11px]">{exp.created_at}</td>
                    <td className="p-3">
                      <Badge variant="success">{exp.status}</Badge>
                    </td>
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
