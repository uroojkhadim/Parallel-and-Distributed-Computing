import React from 'react';
import { useSocket } from '../context/SocketContext';
import { WorkerCard } from '../components/WorkerCard';
import { Cpu, Server, HardDrive, Terminal } from 'lucide-react';

export const Workers = () => {
  const { workers, getOnlineWorkersCount } = useSocket();

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-2xl font-bold text-slate-100 tracking-tight">Distributed Worker Nodes</h2>
        <p className="text-slate-400 text-sm">Detailed monitoring and hardware status of lab computers</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {workers.map((w) => (
          <WorkerCard key={w.worker_id} worker={w} />
        ))}
      </div>

      {/* Instructions for starting workers */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-4">
        <h3 className="text-base font-semibold text-slate-200 flex items-center gap-2">
          <Terminal className="w-5 h-5 text-brand-400" />
          <span>How to Connect Lab Machines as Workers</span>
        </h3>
        <p className="text-sm text-slate-400">
          On each of the 3 lab computers (PC-01, PC-02, PC-03), clone the repository and run the worker agent:
        </p>

        <div className="bg-slate-950 p-4 rounded-lg border border-slate-800 font-mono text-xs text-brand-400 space-y-2">
          <div># PC-01:</div>
          <div className="text-slate-200">python worker/worker.py --coordinator-host 192.168.1.100 --coordinator-port 5000 --worker-id PC-01</div>
          
          <div className="pt-2 text-brand-400"># PC-02:</div>
          <div className="text-slate-200">python worker/worker.py --coordinator-host 192.168.1.100 --coordinator-port 5000 --worker-id PC-02</div>
          
          <div className="pt-2 text-brand-400"># PC-03:</div>
          <div className="text-slate-200">python worker/worker.py --coordinator-host 192.168.1.100 --coordinator-port 5000 --worker-id PC-03</div>
        </div>
      </div>
    </div>
  );
};
