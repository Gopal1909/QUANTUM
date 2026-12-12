import React, { useEffect, useState } from 'react';
import { Badge } from '../components/Badge';
import { PaperOrder, PaperFill } from '../types';
import { Terminal, Send, XCircle, CheckCircle, Clock } from 'lucide-react';

export const PaperTerminalPage: React.FC = () => {
  const [orders, setOrders] = useState<PaperOrder[]>([]);
  const [fills, setFills] = useState<PaperFill[]>([]);
  const [tab, setTab] = useState<'orders' | 'fills'>('orders');

  // Order submission state
  const [symbol, setSymbol] = useState<string>('NSE:TCS');
  const [side, setSide] = useState<'BUY' | 'SELL'>('BUY');
  const [qty, setQty] = useState<number>(5);
  const [orderType, setOrderType] = useState<string>('MARKET');
  const [limitPx, setLimitPx] = useState<string>('3500.00');
  const [submitMsg, setSubmitMsg] = useState<string | null>(null);

  const fetchOrdersAndFills = async () => {
    try {
      const [resOrd, resFill] = await Promise.all([
        fetch('/api/v1/paper/orders'),
        fetch('/api/v1/paper/fills'),
      ]);
      if (resOrd.ok) {
        const d = await resOrd.json();
        setOrders(d.orders || []);
      }
      if (resFill.ok) {
        const d = await resFill.json();
        setFills(d.fills || []);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    fetchOrdersAndFills();
    const interval = setInterval(fetchOrdersAndFills, 3000);
    return () => clearInterval(interval);
  }, []);

  const handleSubmitOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const payload: any = {
        instrument: symbol,
        side,
        quantity: Number(qty),
        order_type: orderType,
        strategy: 'DASHBOARD_PAPER_TERMINAL',
      };
      if (orderType === 'LIMIT') {
        payload.limit_price = parseFloat(limitPx);
      }

      const res = await fetch('/api/v1/paper/order/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (res.ok) {
        setSubmitMsg(`Order submitted: ${data.paper_order_id} (${data.order_status})`);
        fetchOrdersAndFills();
        setTimeout(() => setSubmitMsg(null), 4000);
      } else {
        alert(`Order rejected by RiskGate: ${data.detail || 'Limit breach'}`);
      }
    } catch (err: any) {
      alert(`Submission error: ${err.message}`);
    }
  };

  const handleCancel = async (id: string) => {
    try {
      const res = await fetch(`/api/v1/paper/order/cancel/${id}`, { method: 'POST' });
      if (res.ok) {
        fetchOrdersAndFills();
      }
    } catch (err: any) {
      alert(`Cancellation failed: ${err.message}`);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between bg-[#111827] border border-[#1F2937] p-4 rounded-lg">
        <div>
          <h1 className="text-xl font-bold font-mono text-white flex items-center space-x-2">
            <Terminal className="w-5 h-5 text-blue-400" />
            <span>PAPER TRADING EXECUTION TERMINAL</span>
          </h1>
          <p className="text-xs text-gray-400 font-mono mt-0.5">
            Simulated local order routing, queue estimation, latency enforcement, and crossing against live quotes.
          </p>
        </div>
        <Badge variant="paper">SIMULATED EXECUTION ONLY</Badge>
      </div>

      {/* Manual Paper Order Ticket */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg p-5">
        <div className="text-xs font-mono font-semibold text-gray-300 uppercase pb-3 border-b border-gray-800 mb-4 flex items-center justify-between">
          <span>SUBMIT PAPER ORDER (LOCAL BROKER)</span>
          <span className="text-[10px] text-gray-400">ENFORCES FUNDED CASH & RISK LIMITS</span>
        </div>

        <form onSubmit={handleSubmitOrder} className="grid grid-cols-1 md:grid-cols-6 gap-4 font-mono text-xs">
          <div>
            <label className="block text-gray-400 mb-1">INSTRUMENT</label>
            <select
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            >
              <option value="NSE:RELIANCE">NSE:RELIANCE</option>
              <option value="NSE:TCS">NSE:TCS</option>
              <option value="NSE:INFY">NSE:INFY</option>
              <option value="NSE:HDFCBANK">NSE:HDFCBANK</option>
            </select>
          </div>

          <div>
            <label className="block text-gray-400 mb-1">SIDE</label>
            <select
              value={side}
              onChange={(e) => setSide(e.target.value as any)}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            >
              <option value="BUY">BUY</option>
              <option value="SELL">SELL</option>
            </select>
          </div>

          <div>
            <label className="block text-gray-400 mb-1">QUANTITY</label>
            <input
              type="number"
              min="1"
              max="500"
              value={qty}
              onChange={(e) => setQty(Number(e.target.value))}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            />
          </div>

          <div>
            <label className="block text-gray-400 mb-1">ORDER TYPE</label>
            <select
              value={orderType}
              onChange={(e) => setOrderType(e.target.value)}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white"
            >
              <option value="MARKET">MARKET</option>
              <option value="LIMIT">LIMIT</option>
            </select>
          </div>

          <div>
            <label className="block text-gray-400 mb-1">LIMIT PRICE (₹)</label>
            <input
              type="text"
              disabled={orderType !== 'LIMIT'}
              value={limitPx}
              onChange={(e) => setLimitPx(e.target.value)}
              className="w-full bg-[#0B0F17] border border-gray-800 rounded px-3 py-2 text-white disabled:opacity-40"
            />
          </div>

          <div className="flex items-end">
            <button
              type="submit"
              className="w-full flex items-center justify-center space-x-2 py-2 px-4 bg-blue-600 hover:bg-blue-500 text-white font-bold rounded transition-colors"
            >
              <Send className="w-3.5 h-3.5" />
              <span>TRANSMIT</span>
            </button>
          </div>
        </form>

        {submitMsg && (
          <div className="mt-3 text-xs font-mono text-emerald-400 bg-emerald-950/40 p-2 rounded border border-emerald-800">
            {submitMsg}
          </div>
        )}
      </div>

      {/* Tabs for Orders vs Fills */}
      <div className="bg-[#111827] border border-[#1F2937] rounded-lg overflow-hidden">
        <div className="p-3 border-b border-gray-800 flex items-center space-x-4">
          <button
            onClick={() => setTab('orders')}
            className={`font-mono text-xs px-3 py-1.5 rounded transition-colors ${
              tab === 'orders' ? 'bg-blue-600/20 text-blue-400 border border-blue-500/30' : 'text-gray-400 hover:text-white'
            }`}
          >
            ORDER LIFECYCLE ({orders.length})
          </button>
          <button
            onClick={() => setTab('fills')}
            className={`font-mono text-xs px-3 py-1.5 rounded transition-colors ${
              tab === 'fills' ? 'bg-blue-600/20 text-blue-400 border border-blue-500/30' : 'text-gray-400 hover:text-white'
            }`}
          >
            EXECUTED FILLS ({fills.length})
          </button>
        </div>

        <div className="overflow-x-auto">
          {tab === 'orders' ? (
            <table className="w-full text-left font-mono text-xs">
              <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
                <tr>
                  <th className="p-3">Paper Order ID</th>
                  <th className="p-3">Strategy</th>
                  <th className="p-3">Instrument</th>
                  <th className="p-3">Side</th>
                  <th className="p-3">Qty</th>
                  <th className="p-3">Filled</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Fees</th>
                  <th className="p-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {orders.map((ord) => (
                  <tr key={ord.paper_order_id} className="hover:bg-[#161F30]">
                    <td className="p-3 font-bold text-white">{ord.paper_order_id}</td>
                    <td className="p-3 text-gray-400">{ord.strategy}</td>
                    <td className="p-3 text-white">{ord.instrument}</td>
                    <td className="p-3">
                      <span className={ord.side.includes('BUY') ? 'text-emerald-400' : 'text-rose-400'}>
                        {ord.side}
                      </span>
                    </td>
                    <td className="p-3 text-white">{ord.quantity}</td>
                    <td className="p-3 text-gray-300">{ord.filled_quantity}</td>
                    <td className="p-3">
                      <Badge
                        variant={
                          ord.status === 'FILLED'
                            ? 'success'
                            : ord.status === 'ACKNOWLEDGED' || ord.status === 'PARTIALLY_FILLED'
                            ? 'info'
                            : ord.status === 'CANCELLED'
                            ? 'neutral'
                            : 'danger'
                        }
                      >
                        {ord.status}
                      </Badge>
                    </td>
                    <td className="p-3 text-gray-300">₹{ord.total_fees.toFixed(2)}</td>
                    <td className="p-3 text-right">
                      {ord.status === 'ACKNOWLEDGED' && (
                        <button
                          onClick={() => handleCancel(ord.paper_order_id)}
                          className="px-2 py-1 bg-rose-950 hover:bg-rose-900 border border-rose-800 text-rose-300 rounded text-[10px]"
                        >
                          Cancel
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <table className="w-full text-left font-mono text-xs">
              <thead className="bg-[#0B0F17] text-gray-400 border-b border-gray-800 uppercase text-[10px]">
                <tr>
                  <th className="p-3">Fill ID</th>
                  <th className="p-3">Paper Order ID</th>
                  <th className="p-3">Instrument</th>
                  <th className="p-3">Side</th>
                  <th className="p-3">Fill Price</th>
                  <th className="p-3">Quantity</th>
                  <th className="p-3">Fee (STT/GST/Exch)</th>
                  <th className="p-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {fills.map((f) => (
                  <tr key={f.fill_id} className="hover:bg-[#161F30]">
                    <td className="p-3 font-bold text-white">{f.fill_id}</td>
                    <td className="p-3 text-gray-400">{f.paper_order_id}</td>
                    <td className="p-3 text-white">{f.instrument}</td>
                    <td className="p-3">
                      <span className={f.side.includes('BUY') ? 'text-emerald-400' : 'text-rose-400'}>
                        {f.side}
                      </span>
                    </td>
                    <td className="p-3 text-emerald-400 font-bold">₹{f.fill_price.toFixed(2)}</td>
                    <td className="p-3 text-white">{f.quantity}</td>
                    <td className="p-3 text-gray-300">₹{f.fee.toFixed(2)}</td>
                    <td className="p-3 text-gray-400 text-[11px]">{f.fill_ts}</td>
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
