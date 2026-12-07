import React from 'react';
import { StatusBadge } from './StatusBadge';
import { ProgressBar } from './ProgressBar';
import { Cpu, HardDrive, CpuIcon, Network } from 'lucide-react';

export const WorkerCard = ({ worker, activeProgress = null }) => {
  const {
    worker_id,
    hostname,
    ip,
    cpu_cores,
    ram_gb,
    gpu_info,
    status,
    cpu_percent,
    ram_percent,
    current_task_id,
    tasks_completed
  } = worker;

  return (
    <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 shadow-xl hover:border-slate-700 transition-all flex flex-col justify-between">
      <div>
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-slate-800 rounded-lg border border-slate-700 text-brand-500 font-mono font-bold text-sm">
              {worker_id}
            </div>
            <div>
              <h3 className="font-semibold text-slate-100 text-base">{hostname}</h3>
              <div className="flex items-center gap-1.5 text-xs text-slate-400 font-mono">
                <Network className="w-3.5 h-3.5 text-slate-500" />
                {ip}
              </div>
            </div>
          </div>
          <StatusBadge status={status} />
        </div>

        {/* Task Progress Overlay if running */}
        {activeProgress !== null && (
          <div className="mb-4 bg-brand-500/10 border border-brand-500/30 rounded-lg p-3">
            <ProgressBar label="Active Task Progress" progress={activeProgress} color="emerald" />
          </div>
        )}

        {/* Hardware Telemetry */}
        <div className="space-y-3 mb-5">
          <ProgressBar label={`CPU Utilization (${cpu_cores} Cores)`} progress={cpu_percent} color="blue" />
          <ProgressBar label={`RAM Memory (${ram_gb} GB)`} progress={ram_percent} color="purple" />
        </div>
      </div>

      {/* Footer Specs */}
      <div className="pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-400">
        <div className="flex items-center gap-1">
          <CpuIcon className="w-3.5 h-3.5 text-slate-500" />
          <span>GPU: <strong className="text-slate-300">{gpu_info || 'CPU Only'}</strong></span>
        </div>
        <div className="font-mono">
          Tasks Done: <strong className="text-brand-400">{tasks_completed || 0}</strong>
        </div>
      </div>
    </div>
  );
};
