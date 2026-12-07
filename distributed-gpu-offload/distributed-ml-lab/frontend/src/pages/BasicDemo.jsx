import React, { useState } from 'react';
import { useSocket } from '../context/SocketContext';
import { startBasicDemo } from '../services/api';
import { Calculator, Play, Cpu, Zap, Activity, CheckCircle2 } from 'lucide-react';

export const BasicDemo = () => {
  const { workers, activeTask } = useSocket();
  const [numCalcs, setNumCalcs] = useState(100000);
  const [reqWorkers, setReqWorkers] = useState(3);
  const [loading, setLoading] = useState(false);

  const handleRunDemo = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      await startBasicDemo(numCalcs, reqWorkers);
    } catch (err) {
      alert("Error starting basic demo: " + err.message);
    } finally {
      setLoading(false);
    }
  };

  const currentResult = activeTask?.task_type === 'BASIC_CALC' ? activeTask : null;

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-2xl font-bold text-slate-100 tracking-tight">Level 1 — Basic Distributed Computing Demo</h2>
        <p className="text-slate-400 text-sm">Demonstrate parallel range partitioning and sum reduction across lab machines</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Input Form */}
        <div className="lg:col-span-1 bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-5">
          <h3 className="text-base font-semibold text-slate-200 flex items-center gap-2 border-b border-slate-800 pb-3">
            <Calculator className="w-5 h-5 text-brand-400" />
            <span>Calculation Parameters</span>
          </h3>

          <form onSubmit={handleRunDemo} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Total Numbers to Calculate</label>
              <input
                type="number"
                value={numCalcs}
                onChange={(e) => setNumCalcs(parseInt(e.target.value) || 10000)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              />
              <span className="text-[11px] text-slate-500 mt-1 block">e.g. 100,000 numbers split among workers</span>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Target Worker PCs</label>
              <select
                value={reqWorkers}
                onChange={(e) => setReqWorkers(parseInt(e.target.value))}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              >
                <option value={1}>1 Worker (Single PC baseline)</option>
                <option value={2}>2 Workers (PC-01 + PC-02)</option>
                <option value={3}>3 Workers (PC-01 + PC-02 + PC-03)</option>
              </select>
            </div>

            {/* Range Split Preview */}
            <div className="bg-slate-950 p-3 rounded-lg border border-slate-800 text-xs font-mono space-y-1">
              <span className="text-slate-400 font-sans block mb-1">Range Partition Preview:</span>
              {Array.from({ length: reqWorkers }).map((_, i) => {
                const chunk = Math.ceil(numCalcs / reqWorkers);
                const s = i * chunk + 1;
                const e = Math.min((i + 1) * chunk, numCalcs);
                return (
                  <div key={i} className="text-slate-300">
                    PC-0{i+1}: <span className="text-brand-400">[{s.toLocaleString()} .. {e.toLocaleString()}]</span>
                  </div>
                );
              })}
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 bg-brand-600 hover:bg-brand-500 text-white font-semibold text-sm rounded-lg shadow-lg shadow-brand-600/20 flex items-center justify-center gap-2 transition disabled:opacity-50"
            >
              <Play className="w-4 h-4 fill-white" />
              {loading ? 'Submitting Task...' : 'EXECUTE PARALLEL COMPUTATION'}
            </button>
          </form>
        </div>

        {/* Live Execution Output & Metrics */}
        <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-6">
          <h3 className="text-base font-semibold text-slate-200 border-b border-slate-800 pb-3 flex items-center justify-between">
            <span>Execution Performance Metrics</span>
            {currentResult?.status === 'COMPLETED' && (
              <span className="text-xs bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 px-2.5 py-1 rounded-full flex items-center gap-1 font-mono">
                <CheckCircle2 className="w-3.5 h-3.5" /> Calculation Done
              </span>
            )}
          </h3>

          {!currentResult ? (
            <div className="text-center py-16 text-slate-500">
              Submit a calculation job to observe speedup and parallel efficiency across lab PCs.
            </div>
          ) : (
            <div className="space-y-6">
              {/* Stat Cards */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-xs font-mono">
                <div className="bg-slate-950 p-4 rounded-xl border border-slate-800">
                  <span className="text-slate-400 font-sans block mb-1">Sequential Time</span>
                  <div className="text-xl font-bold text-slate-100">{currentResult.sequential_time}s</div>
                </div>

                <div className="bg-slate-950 p-4 rounded-xl border border-slate-800">
                  <span className="text-slate-400 font-sans block mb-1">Parallel Time</span>
                  <div className="text-xl font-bold text-brand-400">{currentResult.execution_time}s</div>
                </div>

                <div className="bg-slate-950 p-4 rounded-xl border border-slate-800">
                  <span className="text-slate-400 font-sans block mb-1">Speedup (S)</span>
                  <div className="text-xl font-bold text-amber-400">{currentResult.speedup}x</div>
                </div>

                <div className="bg-slate-950 p-4 rounded-xl border border-slate-800">
                  <span className="text-slate-400 font-sans block mb-1">Efficiency (E)</span>
                  <div className="text-xl font-bold text-blue-400">{currentResult.efficiency}%</div>
                </div>
              </div>

              {/* Mathematical Formulas */}
              <div className="bg-slate-950 p-4 rounded-xl border border-slate-800 text-xs font-mono space-y-2 text-slate-300">
                <div className="text-slate-400 font-sans font-semibold mb-1">P&DC Formula Verifications:</div>
                <div>Speedup (S) = T_seq / T_par = {currentResult.sequential_time}s / {currentResult.execution_time}s = <strong className="text-amber-400">{currentResult.speedup}x</strong></div>
                <div>Efficiency (E) = (S / p) * 100% = ({currentResult.speedup} / {currentResult.requested_workers}) * 100% = <strong className="text-blue-400">{currentResult.efficiency}%</strong></div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
