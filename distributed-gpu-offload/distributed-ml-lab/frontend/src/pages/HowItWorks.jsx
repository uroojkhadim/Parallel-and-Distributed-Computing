import React from 'react';
import { BookOpen, Network, Cpu, Server, Zap, ShieldAlert, Award } from 'lucide-react';

export const HowItWorks = () => {
  return (
    <div className="space-y-8 max-w-5xl mx-auto">
      <div>
        <h2 className="text-2xl font-bold text-slate-100 tracking-tight">Educational Guide: Parallel & Distributed Computing</h2>
        <p className="text-slate-400 text-sm">Key concepts and architectural principles behind the Distributed ML Lab platform</p>
      </div>

      {/* Concept Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-3">
          <div className="p-2.5 w-fit rounded-lg bg-brand-500/10 border border-brand-500/20 text-brand-400">
            <Network className="w-5 h-5" />
          </div>
          <h3 className="text-base font-bold text-slate-100">1. Socket Programming (Network Layer)</h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            Computers on the same LAN do not share a single physical RAM. They communicate explicitly over TCP sockets. 
            The Coordinator listens on TCP Port 5000 while Worker agents register sending JSON packets with their hardware capabilities and periodic heartbeats.
          </p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-3">
          <div className="p-2.5 w-fit rounded-lg bg-blue-500/10 border border-blue-500/20 text-blue-400">
            <Cpu className="w-5 h-5" />
          </div>
          <h3 className="text-base font-bold text-slate-100">2. Multiprocessing vs OpenMP</h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            <strong>Distributed Parallelism:</strong> PC-01 + PC-02 + PC-03 working across network.<br />
            <strong>Local Parallelism:</strong> Inside PC-01, Python <code className="text-brand-400">multiprocessing.Pool</code> distributes sub-tasks across all 8 local CPU cores simultaneously.
          </p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-3">
          <div className="p-2.5 w-fit rounded-lg bg-purple-500/10 border border-purple-500/20 text-purple-400">
            <Server className="w-5 h-5" />
          </div>
          <h3 className="text-base font-bold text-slate-100">3. Parameter Synchronization (FedAvg)</h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            Instead of training 3 independent models, workers process local dataset shards and send local gradients/weights to the Coordinator each epoch. 
            The Coordinator averages these weights: <code className="text-brand-400">W_new = (W1 + W2 + W3) / 3</code> and broadcasts the updated model back for the next iteration.
          </p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-3">
          <div className="p-2.5 w-fit rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-400">
            <Award className="w-5 h-5" />
          </div>
          <h3 className="text-base font-bold text-slate-100">4. Speedup & Efficiency Formulas</h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            <strong>Speedup (S):</strong> ratio of single-PC time to parallel time: <code className="text-amber-400">S = T_1 / T_p</code><br />
            <strong>Efficiency (E):</strong> percentage of ideal speedup achieved per worker: <code className="text-blue-400">E = (S / p) * 100%</code>.
          </p>
        </div>
      </div>
    </div>
  );
};
