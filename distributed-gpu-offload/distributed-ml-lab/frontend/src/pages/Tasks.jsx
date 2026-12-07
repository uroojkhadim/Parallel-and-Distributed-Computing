import React, { useState } from 'react';
import { useSocket } from '../context/SocketContext';
import { StatusBadge } from '../components/StatusBadge';
import { ListTodo, CheckCircle2, Clock, AlertCircle, FileText } from 'lucide-react';

export const Tasks = () => {
  const { tasks } = useSocket();
  const [selectedTask, setSelectedTask] = useState(null);

  const activeTaskObj = selectedTask || (tasks.length > 0 ? tasks[tasks.length - 1] : null);

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-2xl font-bold text-slate-100 tracking-tight">Task Queue & History</h2>
        <p className="text-slate-400 text-sm">Monitor queued, running, completed, and failed tasks</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Task List */}
        <div className="lg:col-span-1 bg-slate-900 border border-slate-800 rounded-xl p-4 shadow-lg space-y-3">
          <h3 className="text-base font-semibold text-slate-200 border-b border-slate-800 pb-3 flex items-center gap-2">
            <ListTodo className="w-5 h-5 text-brand-400" />
            <span>Tasks ({tasks.length})</span>
          </h3>

          {tasks.length === 0 ? (
            <div className="text-center py-8 text-xs text-slate-500">No tasks executed yet.</div>
          ) : (
            <div className="space-y-2 max-h-[550px] overflow-y-auto pr-1">
              {tasks.slice().reverse().map((t) => (
                <div
                  key={t.task_id}
                  onClick={() => setSelectedTask(t)}
                  className={`p-3 rounded-lg border text-xs cursor-pointer transition ${
                    activeTaskObj?.task_id === t.task_id
                      ? 'bg-brand-500/10 border-brand-500/40 text-slate-100'
                      : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-mono font-bold text-brand-400">{t.task_id}</span>
                    <StatusBadge status={t.status} />
                  </div>
                  <div className="font-medium text-slate-200 truncate">{t.title}</div>
                  <div className="flex items-center justify-between mt-2 text-[11px] text-slate-500">
                    <span>{t.algorithm}</span>
                    <span>{t.execution_time ? `${t.execution_time}s` : '---'}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Task Detail View */}
        <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-6">
          {!activeTaskObj ? (
            <div className="text-center py-12 text-slate-500">Select a task from the left to view details.</div>
          ) : (
            <>
              <div className="flex items-center justify-between border-b border-slate-800 pb-4">
                <div>
                  <span className="text-xs font-mono text-brand-400 font-bold">{activeTaskObj.task_id}</span>
                  <h3 className="text-xl font-bold text-slate-100">{activeTaskObj.title}</h3>
                  <div className="text-xs text-slate-400 font-mono mt-1">
                    Dataset: <strong className="text-slate-200">{activeTaskObj.dataset_name}</strong> | Algorithm: <strong className="text-slate-200">{activeTaskObj.algorithm}</strong>
                  </div>
                </div>
                <StatusBadge status={activeTaskObj.status} />
              </div>

              {/* Performance Summary */}
              <div className="grid grid-cols-3 gap-4 text-xs">
                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">
                  <span className="text-slate-400">Execution Time</span>
                  <div className="text-lg font-bold font-mono text-slate-100 mt-1">{activeTaskObj.execution_time ? `${activeTaskObj.execution_time}s` : 'In Progress...'}</div>
                </div>
                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">
                  <span className="text-slate-400">Speedup Factor</span>
                  <div className="text-lg font-bold font-mono text-brand-400 mt-1">{activeTaskObj.speedup ? `${activeTaskObj.speedup}x` : '1.0x'}</div>
                </div>
                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800">
                  <span className="text-slate-400">Parallel Efficiency</span>
                  <div className="text-lg font-bold font-mono text-blue-400 mt-1">{activeTaskObj.efficiency ? `${activeTaskObj.efficiency}%` : '100%'}</div>
                </div>
              </div>

              {/* Worker Assignments */}
              <div>
                <h4 className="text-sm font-semibold text-slate-200 mb-3">Worker Data Partition Assignments</h4>
                <div className="bg-slate-950 rounded-lg border border-slate-800 overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="text-slate-400 border-b border-slate-800 font-mono">
                      <tr>
                        <th className="p-2.5">Worker</th>
                        <th className="p-2.5">Data Range / Count</th>
                        <th className="p-2.5">Reassigned</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800 text-slate-300 font-mono">
                      {activeTaskObj.worker_assignments?.map((a, idx) => (
                        <tr key={idx}>
                          <td className="p-2.5 font-bold text-brand-400">{a.worker_id}</td>
                          <td className="p-2.5">
                            {a.start !== undefined ? `[${a.start} .. ${a.end}] (${a.count})` : `Index [${a.start_index} .. ${a.end_index}] (${a.sample_count})`}
                          </td>
                          <td className="p-2.5 text-slate-400">{a.reassigned ? 'Yes (Fault Tolerance)' : 'No'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Log Terminal */}
              <div>
                <h4 className="text-sm font-semibold text-slate-200 mb-2 flex items-center gap-2">
                  <FileText className="w-4 h-4 text-slate-400" />
                  <span>Execution Logs</span>
                </h4>
                <div className="bg-slate-950 p-3 rounded-lg border border-slate-800 font-mono text-xs text-slate-300 h-40 overflow-y-auto space-y-1">
                  {activeTaskObj.logs?.map((l, idx) => (
                    <div key={idx}>{l}</div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
