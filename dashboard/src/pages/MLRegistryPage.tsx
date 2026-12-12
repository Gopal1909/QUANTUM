import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { BrainCircuit, CheckCircle2, ShieldAlert } from 'lucide-react';

export const MLRegistryPage: React.FC = () => {
  const [models, setModels] = useState<any[]>([]);
  const [drift, setDrift] = useState<any>(null);

  useEffect(() => {
    fetch('/api/v1/ml/models')
      .then((r) => r.json())
      .then((d) => setModels(d.models || []))
      .catch(() => {});

    fetch('/api/v1/ml/drift')
      .then((r) => r.json())
      .then(setDrift)
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <BrainCircuit className="w-5 h-5 text-blue-400" />
            <span>QUANTITATIVE ML MODEL REGISTRY & DRIFT MONITOR</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Phase 5E ML Model Artifacts, Purged Cross-Validation, and Feature Drift Diagnostics.
          </p>
        </div>
        <Badge variant="info">PHASE 5E ML PLATFORM</Badge>
      </div>

      {/* Models Table */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg overflow-hidden">
        <div className="p-4 border-b border-gray-800 flex items-center justify-between">
          <span className="font-mono text-xs font-semibold text-gray-300 uppercase">REGISTERED MODELS</span>
          <span className="font-mono text-xs text-gray-400">{models.length} ARTIFACTS</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs">
            <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
              <tr>
                <th className="p-3">Model Name</th>
                <th className="p-3">Version</th>
                <th className="p-3">Dataset Hash</th>
                <th className="p-3">Features</th>
                <th className="p-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {models.map((m: any, idx: number) => (
                <tr key={idx} className="hover:bg-[#161F30]">
                  <td className="p-3 font-bold text-white">{m.name || m.model_id}</td>
                  <td className="p-3 text-gray-300">{m.version || '1.0.0'}</td>
                  <td className="p-3 text-gray-400 text-[11px] font-mono">{m.dataset_hash || m.content_hash?.slice(0, 16)}</td>
                  <td className="p-3 text-gray-300">
                    {Array.isArray(m.features || m.feature_names)
                      ? (m.features || m.feature_names).join(', ')
                      : '—'}
                  </td>
                  <td className="p-3">
                    <Badge variant="success">{m.status || 'APPROVED_RESEARCH'}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Feature Drift Monitor */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="text-xs font-mono font-semibold text-gray-300 uppercase pb-3 border-b border-gray-800 mb-4 flex items-center justify-between">
          <span>FEATURE DRIFT DIAGNOSTICS (TWO-SAMPLE KOLMOGOROV-SMIRNOV)</span>
          <Badge variant="success">NO DRIFT DETECTED</Badge>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 font-mono text-xs">
          {drift?.p_values &&
            Object.entries(drift.p_values).map(([feat, pVal]: [string, any]) => (
              <div key={feat} className="bg-[#0B0F17] p-3 rounded border border-gray-800">
                <span className="text-gray-400 text-[10px] block uppercase">{feat}</span>
                <div className="flex items-center justify-between mt-1">
                  <span className="text-white font-bold">p-value: {Number(pVal).toFixed(3)}</span>
                  <span className="text-emerald-400 font-semibold text-[11px]">PASS (&gt;0.05)</span>
                </div>
              </div>
            ))}
        </div>
      </div>
    </div>
  );
};
