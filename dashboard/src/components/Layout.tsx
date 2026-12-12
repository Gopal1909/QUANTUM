import React, { useState, useEffect } from 'react';
import {
  LayoutDashboard,
  LineChart,
  Cpu,
  Terminal,
  FlaskConical,
  History,
  ShieldAlert,
  Layers,
  Percent,
  BrainCircuit,
  Activity,
  ListTree,
  ScrollText,
  Settings,
  AlertTriangle,
  Radio,
  Clock,
  Shield,
  X,
} from 'lucide-react';
import { Badge } from './Badge';

interface LayoutProps {
  activeTab: string;
  onTabChange: (tab: string) => void;
  children: React.ReactNode;
}

export const Layout: React.FC<LayoutProps> = ({ activeTab, onTabChange, children }) => {
  const [quotes, setQuotes] = useState<Record<string, number>>({
    'NSE:RELIANCE': 2500.0,
    'NSE:TCS': 3500.0,
    'NSE:INFY': 1500.0,
    'NSE:HDFCBANK': 1650.0,
  });
  const [wsConnected, setWsConnected] = useState<boolean>(false);
  const [showKillModal, setShowKillModal] = useState<boolean>(false);
  const [killReason, setKillReason] = useState<string>('Emergency manual trigger from dashboard');
  const [isHalted, setIsHalted] = useState<boolean>(false);

  // Connect WebSocket for live quotes
  useEffect(() => {
    let ws: WebSocket | null = null;
    let timer: any = null;

    const connect = () => {
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsUrl = `${protocol}//${window.location.host}/ws/live`;
      try {
        ws = new WebSocket(wsUrl);
        ws.onopen = () => {
          setWsConnected(true);
        };
        ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data);
            if (data.type === 'MARKET_TICK' && data.quotes) {
              setQuotes((prev) => ({ ...prev, ...data.quotes }));
            }
          } catch {
            // ignore malformed
          }
        };
        ws.onclose = () => {
          setWsConnected(false);
          timer = setTimeout(connect, 3000);
        };
        ws.onerror = () => {
          setWsConnected(false);
          ws?.close();
        };
      } catch {
        setWsConnected(false);
        timer = setTimeout(connect, 3000);
      }
    };

    connect();
    return () => {
      ws?.close();
      clearTimeout(timer);
    };
  }, []);

  const handleTriggerKillSwitch = async () => {
    try {
      const res = await fetch('/api/v1/risk/kill_switch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason: killReason }),
      });
      if (res.ok) {
        setIsHalted(true);
        setShowKillModal(false);
      }
    } catch (e) {
      alert('Failed to trigger kill switch: ' + String(e));
    }
  };

  const navItems = [
    { id: 'overview', label: 'Overview', icon: LayoutDashboard, group: 'CORE' },
    { id: 'market', label: 'Market Monitor', icon: LineChart, group: 'CORE' },
    { id: 'data_health', label: 'Data Infrastructure', icon: Activity, group: 'CORE' },
    { id: 'portfolio', label: 'Portfolio & Risk', icon: ShieldAlert, group: 'CORE' },

    { id: 'strategies', label: 'Strategy Lab', icon: Cpu, group: 'EXECUTION' },
    { id: 'paper', label: 'Paper Terminal', icon: Terminal, group: 'EXECUTION' },
    { id: 'market_making', label: 'Market Making', icon: Layers, group: 'EXECUTION' },

    { id: 'research', label: 'Research Hub', icon: FlaskConical, group: 'QUANT RESEARCH' },
    { id: 'backtests', label: 'Backtesting', icon: History, group: 'QUANT RESEARCH' },
    { id: 'options', label: 'Options Analytics', icon: Percent, group: 'QUANT RESEARCH' },
    { id: 'ml', label: 'ML Model Registry', icon: BrainCircuit, group: 'QUANT RESEARCH' },
    { id: 'experiments', label: 'Experiment Tracker', icon: ListTree, group: 'QUANT RESEARCH' },

    { id: 'audit', label: 'Audit Logs', icon: ScrollText, group: 'GOVERNANCE' },
    { id: 'settings', label: 'Settings', icon: Settings, group: 'GOVERNANCE' },
  ];

  return (
    <div className="flex h-screen bg-[#0B0F17] text-gray-200 overflow-hidden font-sans">
      {/* Sidebar */}
      <aside className="w-64 bg-[#0F141F] border-r border-[#1F2937] flex flex-col flex-shrink-0 z-20">
        <div className="p-4 border-b border-[#1F2937] flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <div className="w-3 h-3 rounded-full bg-blue-500 animate-pulse"></div>
            <span className="font-mono font-bold tracking-wider text-white text-base">QUANTUM</span>
            <span className="text-[10px] font-mono text-gray-400 bg-gray-800 px-1.5 py-0.5 rounded">v1.0</span>
          </div>
          <Badge variant="paper">PAPER</Badge>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-6">
          {['CORE', 'EXECUTION', 'QUANT RESEARCH', 'GOVERNANCE'].map((grp) => {
            const items = navItems.filter((i) => i.group === grp);
            return (
              <div key={grp}>
                <div className="text-[10px] font-mono font-semibold text-gray-400 uppercase tracking-wider px-3 mb-2">
                  {grp}
                </div>
                <div className="space-y-1">
                  {items.map((item) => {
                    const Icon = item.icon;
                    const isActive = activeTab === item.id;
                    return (
                      <button
                        key={item.id}
                        onClick={() => onTabChange(item.id)}
                        className={`w-full flex items-center space-x-3 px-3 py-2 rounded-md text-xs font-medium transition-colors ${
                          isActive
                            ? 'bg-blue-600/20 text-blue-400 border border-blue-500/30'
                            : 'text-gray-300 hover:bg-[#161F30] hover:text-white'
                        }`}
                      >
                        <Icon className={`w-4 h-4 ${isActive ? 'text-blue-400' : 'text-gray-400'}`} />
                        <span>{item.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        {/* Safety Boundary Banner */}
        <div className="p-3 border-t border-[#1F2937] bg-[#0A0D14]">
          <div className="flex items-center space-x-2 text-[11px] text-gray-400">
            <Shield className="w-3.5 h-3.5 text-emerald-400" />
            <span>Execution Isolation:</span>
          </div>
          <div className="text-[10px] font-mono text-emerald-400 mt-0.5">
            LOCAL PAPER BROKER ONLY
          </div>
          <div className="text-[9px] font-mono text-gray-400">
            Live execution is structurally unavailable.
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* Top Navigation & Status Bar */}
        <header className="h-14 bg-[#0F141F] border-b border-[#1F2937] flex items-center justify-between px-6 flex-shrink-0 z-10">
          {/* Market Ticker Ribbon */}
          <div className="flex items-center space-x-6 overflow-x-auto py-1">
            <div className="flex items-center space-x-2 text-xs font-mono text-gray-400">
              <Radio className={`w-3.5 h-3.5 ${wsConnected ? 'text-emerald-400 animate-pulse' : 'text-rose-400'}`} />
              <span className={wsConnected ? 'text-emerald-400' : 'text-rose-400'}>
                {wsConnected ? 'FEED ONLINE' : 'FEED CONNECTING'}
              </span>
            </div>

            <div className="h-4 w-px bg-gray-800"></div>

            <div className="flex items-center space-x-4 text-xs font-mono">
              {Object.entries(quotes).map(([sym, px]) => (
                <div key={sym} className="flex items-center space-x-1.5">
                  <span className="text-gray-400">{sym.replace('NSE:', '')}</span>
                  <span className="text-white font-semibold">₹{px.toFixed(2)}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Right Status Controls */}
          <div className="flex items-center space-x-4">
            <div className="flex items-center space-x-1.5 text-xs font-mono text-gray-400">
              <Clock className="w-3.5 h-3.5 text-gray-400" />
              <span>Asia/Kolkata (IST)</span>
            </div>

            {isHalted ? (
              <Badge variant="danger" className="animate-pulse">
                TRADING HALTED
              </Badge>
            ) : (
              <button
                onClick={() => setShowKillModal(true)}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-rose-950/80 hover:bg-rose-900 border border-rose-800 text-rose-300 rounded text-xs font-mono font-medium transition-colors"
              >
                <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />
                <span>KILL SWITCH</span>
              </button>
            )}
          </div>
        </header>

        {/* Dynamic Page Container */}
        <main className="flex-1 overflow-y-auto p-6 bg-[#0B0F17]">
          {children}
        </main>
      </div>

      {/* Kill Switch Modal */}
      {showKillModal && (
        <div className="fixed inset-0 bg-black/75 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-[#111827] border border-rose-800/80 rounded-lg max-w-md w-full p-6 shadow-2xl">
            <div className="flex items-center justify-between pb-3 border-b border-gray-800">
              <div className="flex items-center space-x-2 text-rose-400 font-bold font-mono">
                <AlertTriangle className="w-5 h-5" />
                <span>EMERGENCY KILL SWITCH</span>
              </div>
              <button onClick={() => setShowKillModal(false)} className="text-gray-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="py-4 text-xs text-gray-300 space-y-2">
              <p className="font-semibold text-rose-300">
                Are you sure you want to trigger the global emergency kill switch?
              </p>
              <ul className="list-disc pl-5 space-y-1 text-gray-400">
                <li>Suspends all active paper strategies immediately.</li>
                <li>Cancels all open and resting orders in the paper broker.</li>
                <li>Logs an immutable emergency audit event.</li>
              </ul>
              <div className="mt-4">
                <label className="block text-[11px] font-mono text-gray-400 mb-1">REASON / OPERATOR NOTE:</label>
                <input
                  type="text"
                  value={killReason}
                  onChange={(e) => setKillReason(e.target.value)}
                  className="w-full bg-[#0B0F17] border border-[#1F2937] rounded px-3 py-1.5 text-xs text-white font-mono focus:border-rose-500 focus:outline-none"
                />
              </div>
            </div>
            <div className="flex items-center justify-end space-x-3 pt-3 border-t border-gray-800">
              <button
                onClick={() => setShowKillModal(false)}
                className="px-4 py-2 text-xs font-mono text-gray-400 hover:text-white"
              >
                Cancel
              </button>
              <button
                onClick={handleTriggerKillSwitch}
                className="px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white font-mono text-xs font-bold rounded"
              >
                CONFIRM HALT
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
