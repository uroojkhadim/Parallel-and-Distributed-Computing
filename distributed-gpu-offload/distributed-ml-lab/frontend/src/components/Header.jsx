import React from 'react';
import { useSocket } from '../context/SocketContext';
import { Server, Activity, Radio, Cpu } from 'lucide-react';

export const Header = () => {
  const { connected, workers, getOnlineWorkersCount, avgCpu, avgRam } = useSocket();
  const onlineCount = getOnlineWorkersCount();

  return (
    <header className="h-16 bg-slate-900/90 border-b border-slate-800 px-6 flex items-center justify-between sticky top-0 z-30 backdrop-blur-md">
      <div className="flex items-center gap-3">
        <h1 className="text-lg font-bold text-slate-100 flex items-center gap-2">
          <Server className="w-5 h-5 text-brand-500" />
          <span>Distributed ML Lab</span>
        </h1>
        <span className="text-xs bg-slate-800 text-slate-400 px-2.5 py-0.5 rounded-full border border-slate-700 font-mono">
          Parallel & Distributed Platform
        </span>
      </div>

      <div className="flex items-center gap-6 text-sm">
        {/* Cluster Workers Indicator */}
        <div className="flex items-center gap-2 bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
          <Cpu className="w-4 h-4 text-brand-400" />
          <span className="text-xs text-slate-400">Workers Online:</span>
          <span className="font-mono font-bold text-slate-200">{onlineCount} / 3</span>
        </div>

        {/* Avg Load */}
        <div className="hidden md:flex items-center gap-4 text-xs font-mono text-slate-400">
          <div>Avg CPU: <strong className="text-slate-200">{avgCpu}%</strong></div>
          <div>Avg RAM: <strong className="text-slate-200">{avgRam}%</strong></div>
        </div>

        {/* Connection Status */}
        <div className="flex items-center gap-2">
          <span className={`w-2.5 h-2.5 rounded-full ${connected ? 'bg-emerald-500 animate-pulse' : 'bg-rose-500'}`} />
          <span className="text-xs font-semibold text-slate-300">
            {connected ? 'CLUSTER READY' : 'DISCONNECTED'}
          </span>
        </div>
      </div>
    </header>
  );
};
