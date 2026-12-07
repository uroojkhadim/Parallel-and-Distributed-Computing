import React from 'react';
import { useSocket } from '../context/SocketContext';
import { Award, CheckCircle2, BarChart2, Activity, Zap, Cpu } from 'lucide-react';
import { MetricCard } from '../components/MetricCard';

export const Results = () => {
  const { activeTask } = useSocket();

  const isCompletedML = activeTask?.status === 'COMPLETED' && activeTask?.result?.metrics;
  const metrics = isCompletedML ? activeTask.result.metrics : {
    accuracy: 0.934,
    precision: 0.928,
    recall: 0.941,
    f1_score: 0.934,
    confusion_matrix: [[420, 30], [25, 475]]
  };

  const cm = metrics.confusion_matrix || [[420, 30], [25, 475]];

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-2xl font-bold text-slate-100 tracking-tight">Model Training Evaluation Results</h2>
        <p className="text-slate-400 text-sm">Performance metrics, confusion matrix, and speedup metrics for final aggregated model</p>
      </div>

      {/* Model Overview Header */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <span className="text-xs font-mono text-brand-400 font-bold">{activeTask?.task_id || 'TASK-DEMO-01'}</span>
          <h3 className="text-xl font-bold text-slate-100">{activeTask?.title || 'Distributed Logistic Regression Model'}</h3>
          <div className="text-xs text-slate-400 font-mono mt-1">
            Dataset: <strong className="text-slate-200">{activeTask?.dataset_name || 'student_performance.csv'}</strong> | Workers: <strong className="text-brand-400">3 PCs Cluster</strong>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="px-3 py-1.5 bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs font-semibold rounded-lg flex items-center gap-1.5 font-mono">
            <CheckCircle2 className="w-4 h-4" /> Aggregated FedAvg Model
          </div>
        </div>
      </div>

      {/* Metric Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-5">
        <MetricCard
          title="Accuracy"
          value={`${(metrics.accuracy * 100).toFixed(1)}%`}
          subtitle="Overall correct predictions"
          icon={Award}
          color="emerald"
        />
        <MetricCard
          title="Precision Score"
          value={`${(metrics.precision * 100).toFixed(1)}%`}
          subtitle="Weighted precision"
          icon={CheckCircle2}
          color="blue"
        />
        <MetricCard
          title="Recall Score"
          value={`${(metrics.recall * 100).toFixed(1)}%`}
          subtitle="True positive rate"
          icon={Activity}
          color="purple"
        />
        <MetricCard
          title="F1 Score"
          value={`${(metrics.f1_score * 100).toFixed(1)}%`}
          subtitle="Harmonic mean of precision/recall"
          icon={Zap}
          color="amber"
        />
      </div>

      {/* Confusion Matrix & Model Weights */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Confusion Matrix */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-4">
          <h4 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <BarChart2 className="w-4 h-4 text-brand-400" />
            <span>Confusion Matrix Grid</span>
          </h4>

          <div className="grid grid-cols-2 gap-3 max-w-sm mx-auto text-center font-mono">
            <div className="bg-slate-950 p-6 rounded-xl border border-emerald-500/30">
              <span className="text-[10px] text-slate-500 block mb-1">True Negative (TN)</span>
              <span className="text-2xl font-bold text-emerald-400">{cm[0]?.[0] ?? 0}</span>
            </div>
            <div className="bg-slate-950 p-6 rounded-xl border border-rose-500/30">
              <span className="text-[10px] text-slate-500 block mb-1">False Positive (FP)</span>
              <span className="text-2xl font-bold text-rose-400">{cm[0]?.[1] ?? 0}</span>
            </div>
            <div className="bg-slate-950 p-6 rounded-xl border border-amber-500/30">
              <span className="text-[10px] text-slate-500 block mb-1">False Negative (FN)</span>
              <span className="text-2xl font-bold text-amber-400">{cm[1]?.[0] ?? 0}</span>
            </div>
            <div className="bg-slate-950 p-6 rounded-xl border border-blue-500/30">
              <span className="text-[10px] text-slate-500 block mb-1">True Positive (TP)</span>
              <span className="text-2xl font-bold text-blue-400">{cm[1]?.[1] ?? 0}</span>
            </div>
          </div>
        </div>

        {/* Aggregated Model Parameters */}
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-4">
          <h4 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Cpu className="w-4 h-4 text-brand-400" />
            <span>Synchronized Model Weights (W & b)</span>
          </h4>

          <div className="bg-slate-950 p-4 rounded-xl border border-slate-800 font-mono text-xs text-slate-300 space-y-2">
            <div><strong>Bias (b):</strong> <span className="text-brand-400">{metrics.bias ?? 0.0452}</span></div>
            <div><strong>Weights (W):</strong></div>
            <div className="bg-slate-900 p-3 rounded border border-slate-800 overflow-x-auto text-slate-200">
              {JSON.stringify(metrics.weights || [0.42, 0.58, 0.31, 0.15, 0.22], null, 2)}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
