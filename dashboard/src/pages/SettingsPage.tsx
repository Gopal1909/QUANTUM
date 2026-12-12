import React from 'react';
import { Badge } from '../components/Badge';
import { Settings, Shield, Lock, Sliders, CheckCircle } from 'lucide-react';

export const SettingsPage: React.FC = () => {
  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <Settings className="w-5 h-5 text-blue-400" />
            <span>TERMINAL SETTINGS & ISOLATION CONFIGURATION</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Institutional display parameters, local session governance, and safety boundaries.
          </p>
        </div>
        <Badge variant="neutral">LOCAL OPERATOR ONLY</Badge>
      </div>

      {/* Preferences Panel */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="text-xs font-mono font-semibold text-gray-300 uppercase pb-3 border-b border-gray-800 mb-4 flex items-center space-x-2">
          <Sliders className="w-4 h-4 text-blue-400" />
          <span>DISPLAY & TIME PREFERENCES</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 font-mono text-xs">
          <div>
            <span className="text-gray-400 block mb-1">CANONICAL CURRENCY</span>
            <div className="p-3 bg-[#0B0F17] rounded border border-gray-800 text-white font-bold">
              INR (₹ Indian Rupee)
            </div>
          </div>
          <div>
            <span className="text-gray-400 block mb-1">EXCHANGE TIMEZONE</span>
            <div className="p-3 bg-[#0B0F17] rounded border border-gray-800 text-white font-bold">
              Asia/Kolkata (IST, UTC+05:30)
            </div>
          </div>
          <div>
            <span className="text-gray-400 block mb-1">DATA REFRESH RATE</span>
            <div className="p-3 bg-[#0B0F17] rounded border border-gray-800 text-emerald-400 font-bold">
              Real-time WebSockets (2.0s Heartbeat)
            </div>
          </div>
        </div>
      </div>

      {/* Safety & Execution Boundary Guarantees */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="text-xs font-mono font-semibold text-gray-300 uppercase pb-3 border-b border-gray-800 mb-4 flex items-center space-x-2">
          <Lock className="w-4 h-4 text-emerald-400" />
          <span>STRUCTURAL SAFETY & PAPER ISOLATION GUARANTEES</span>
        </div>

        <div className="space-y-3 font-mono text-xs text-gray-300">
          <div className="flex items-start space-x-3 p-3 bg-[#0B0F17] rounded border border-gray-800">
            <CheckCircle className="w-4 h-4 text-emerald-400 mt-0.5 flex-shrink-0" />
            <div>
              <span className="font-bold text-white block">Localhost-Only API Binding</span>
              <span className="text-gray-400 text-[11px]">
                FastAPI binds strictly to 127.0.0.1 by default. No external ports or public network exposure.
              </span>
            </div>
          </div>

          <div className="flex items-start space-x-3 p-3 bg-[#0B0F17] rounded border border-gray-800">
            <CheckCircle className="w-4 h-4 text-emerald-400 mt-0.5 flex-shrink-0" />
            <div>
              <span className="font-bold text-white block">Structural Live Trading Barrier</span>
              <span className="text-gray-400 text-[11px]">
                All live execution pathways raise HTTP 403 Forbidden. Paper broker is the sole destination.
              </span>
            </div>
          </div>

          <div className="flex items-start space-x-3 p-3 bg-[#0B0F17] rounded border border-gray-800">
            <CheckCircle className="w-4 h-4 text-emerald-400 mt-0.5 flex-shrink-0" />
            <div>
              <span className="font-bold text-white block">Credential Redaction Policy</span>
              <span className="text-gray-400 text-[11px]">
                API tokens and provider secrets are read strictly from environment variables and never logged or serialized to the frontend.
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
