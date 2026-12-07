import React from 'react';
import { useSocket } from '../context/SocketContext';
import { WorkerCard } from '../components/WorkerCard';
import { MetricCard } from '../components/MetricCard';
import { StatusBadge } from '../components/StatusBadge';
import { Cpu, Server, Activity, CheckCircle2, AlertTriangle, Play } from 'lucide-react';
import { Link } from 'react-router-dom';

export const Dashboard = () => {
  const { workers, tasks, activeTask, logs, getOnlineWorkersCount } = useSocket();

  const onlineWorkers = getOnlineWorkersCount();
  const activeTasksCount = tasks.filter(t => t.status === 'RUNNING').length;
  const completedTasksCount = tasks.filter(t => t.status === 'COMPLETED').length;

  return (
    <div className="space-y-8">
      {/* Top Banner & Stats */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-100 tracking-tight">Cluster Overview</h2>
          <p className="text-slate-400 text-sm">Real-time status of 3-PC Lab Distributed Computing Nodes</p>
        </div>

        <div className="flex items-center gap-3">
          <Link
            to="/basic-demo"
            className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 text-sm font-semibold rounded-lg border border-slate-700 transition"
          >
            Run Basic Calculation
          </Link>
          <Link
            to="/ml-experiments"
            className="px-4 py-2 bg-brand-600 hover:bg-brand-500 text-white text-sm font-semibold rounded-lg shadow-lg shadow-brand-600/20 flex items-center gap-2 transition"
          >
            <Play className="w-4 h-4 fill-white" />
            Start ML Training
          </Link>
        </div>
      </div>

      {/* Metric Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-5">
        <MetricCard
          title="Cluster Nodes Online"
          value={`${onlineWorkers} / 3`}
          subtitle={onlineWorkers === 3 ? "All 3 Lab PCs Operational" : "Partial cluster availability"}
          icon={Server}
          color="emerald"
        />
        <MetricCard
          title="Active Running Tasks"
          value={activeTasksCount}
          subtitle="Distributed tasks in flight"
          icon={Activity}
          color="amber"
        />
        <MetricCard
          title="Completed Jobs"
          value={completedTasksCount}
          subtitle="Successful parallel executions"
          icon={CheckCircle2}
          color="blue"
        />
        <MetricCard
          title="Total Cores Utilized"
          value={workers.reduce((acc, w) => acc + (w.cpu_cores || 0), 0)}
          subtitle="Across lab worker nodes"
          icon={Cpu}
          color="purple"
        />
      </div>

      {/* 3 PC Worker Cards Prominently */}
      <div>
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold text-slate-200 flex items-center gap-2">
            <Cpu className="w-5 h-5 text-brand-400" />
            <span>Worker Node Hardware Telemetry</span>
          </h3>
          <span className="text-xs text-slate-500 font-mono">Live WebSocket Updates</span>
        </div>

        {workers.length === 0 ? (
          <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-8 text-center text-slate-400 space-y-3">
            <AlertTriangle className="w-8 h-8 text-amber-400 mx-auto" />
            <p className="font-semibold text-slate-300">No Worker Agents Connected Yet</p>
            <p className="text-xs text-slate-500">Run <code className="bg-slate-800 px-2 py-1 rounded text-slate-300 font-mono">python worker/worker.py --worker-id PC-01</code> on lab machines to connect.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {workers.map((worker) => (
              <WorkerCard
                key={worker.worker_id}
                worker={worker}
                activeProgress={
                  activeTask?.status === 'RUNNING' 
                    ? activeTask?.worker_progress?.[worker.worker_id] ?? null 
                    : null
                }
              />
            ))}
          </div>
        )}
      </div>

      {/* Live System Logs & Recent Tasks */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Recent Tasks */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5 shadow-lg">
          <h3 className="text-base font-semibold text-slate-200 mb-4 flex items-center justify-between">
            <span>Recent Task Queue</span>
            <Link to="/tasks" className="text-xs text-brand-400 hover:underline">View All Tasks →</Link>
          </h3>

          {tasks.length === 0 ? (
            <div className="text-center py-8 text-xs text-slate-500">No tasks created yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-400 border-b border-slate-800 font-mono">
                  <tr>
                    <th className="pb-2">Task ID</th>
                    <th className="pb-2">Algorithm / Title</th>
                    <th className="pb-2">Status</th>
                    <th className="pb-2">Execution Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 text-slate-300 font-mono">
                  {tasks.slice(-5).reverse().map((task) => (
                    <tr key={task.task_id} className="hover:bg-slate-800/30">
                      <td className="py-2.5 font-bold text-brand-400">{task.task_id}</td>
                      <td className="py-2.5 text-slate-200">{task.title || task.algorithm}</td>
                      <td className="py-2.5"><StatusBadge status={task.status} /></td>
                      <td className="py-2.5">{task.execution_time ? `${task.execution_time}s` : '---'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Live Coordinator Stream Log */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5 shadow-lg flex flex-col justify-between">
          <h3 className="text-base font-semibold text-slate-200 mb-3 flex items-center justify-between">
            <span>Coordinator Live Stream</span>
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-ping" />
          </h3>
          <div className="bg-slate-950 border border-slate-800/80 rounded-lg p-3 h-56 overflow-y-auto font-mono text-xs text-slate-300 space-y-1">
            {logs.length === 0 ? (
              <span className="text-slate-600">Waiting for cluster events...</span>
            ) : (
              logs.map((log, idx) => (
                <div key={idx} className="leading-tight text-slate-300">{log}</div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
