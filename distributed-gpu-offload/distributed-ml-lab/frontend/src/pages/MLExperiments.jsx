import React, { useState, useEffect } from 'react';
import { useSocket } from '../context/SocketContext';
import { fetchDatasets, startMLTraining } from '../services/api';
import { ProgressBar } from '../components/ProgressBar';
import { StatusBadge } from '../components/StatusBadge';
import { BrainCircuit, Play, Cpu, Server, Activity, Database, CheckCircle2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

export const MLExperiments = () => {
  const { workers, activeTask } = useSocket();
  const navigate = useNavigate();

  const [datasetsList, setDatasetsList] = useState([]);
  const [selectedDataset, setSelectedDataset] = useState('student_performance.csv');
  const [algorithm, setAlgorithm] = useState('Logistic Regression');
  const [requestedWorkers, setRequestedWorkers] = useState(3);
  const [epochs, setEpochs] = useState(10);
  const [trainSplit, setTrainSplit] = useState(0.80);
  const [loadBalancing, setLoadBalancing] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetchDatasets()
      .then(data => setDatasetsList(data.datasets || []))
      .catch(err => console.error(err));
  }, []);

  const handleStartTraining = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const payload = {
        title: `Distributed ${algorithm} Training`,
        dataset_name: selectedDataset,
        algorithm: algorithm,
        requested_workers: requestedWorkers,
        epochs: epochs,
        train_split: trainSplit,
        target: selectedDataset.includes('iris') ? 'species' : 'passed',
        features: selectedDataset.includes('iris') 
          ? ['sepal_length', 'sepal_width', 'petal_length', 'petal_width']
          : ['matric_score', 'inter_score', 'entry_test', 'attendance', 'study_hours'],
        load_balancing: loadBalancing
      };
      await startMLTraining(payload);
    } catch (err) {
      alert("Error starting training: " + err.message);
    } finally {
      setLoading(false);
    }
  };

  const isMLTask = activeTask?.task_type === 'ML_TRAIN' || activeTask?.task_type === 'COMPARISON';

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-2xl font-bold text-slate-100 tracking-tight">Level 2 / 3 — Distributed Machine Learning Platform</h2>
        <p className="text-slate-400 text-sm">Train ML models across 3 lab computers with parameter & gradient synchronization</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* ML Experiment Configuration Form */}
        <div className="lg:col-span-1 bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-5">
          <h3 className="text-base font-semibold text-slate-200 flex items-center gap-2 border-b border-slate-800 pb-3">
            <BrainCircuit className="w-5 h-5 text-brand-400" />
            <span>Experiment Setup</span>
          </h3>

          <form onSubmit={handleStartTraining} className="space-y-4 text-xs">
            {/* Dataset Selection */}
            <div>
              <label className="block font-medium text-slate-400 mb-1">Dataset</label>
              <select
                value={selectedDataset}
                onChange={(e) => setSelectedDataset(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              >
                {datasetsList.map((d) => (
                  <option key={d.name} value={d.name}>{d.name} ({d.size_mb} MB)</option>
                ))}
              </select>
            </div>

            {/* Algorithm Selection */}
            <div>
              <label className="block font-medium text-slate-400 mb-1">ML Algorithm</label>
              <select
                value={algorithm}
                onChange={(e) => setAlgorithm(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              >
                <option value="Logistic Regression">Logistic Regression (FedAvg Iterative)</option>
                <option value="Linear Regression">Linear Regression (FedAvg Iterative)</option>
                <option value="Decision Tree">Decision Tree (Ensemble Voting)</option>
                <option value="Random Forest">Random Forest (Distributed Estimators)</option>
                <option value="K-Means">K-Means (Centroid Reduction)</option>
              </select>
            </div>

            {/* Workers Count */}
            <div>
              <label className="block font-medium text-slate-400 mb-1">Worker Computers ({requestedWorkers})</label>
              <select
                value={requestedWorkers}
                onChange={(e) => setRequestedWorkers(parseInt(e.target.value))}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              >
                <option value={1}>1 Worker (PC-01)</option>
                <option value={2}>2 Workers (PC-01, PC-02)</option>
                <option value={3}>3 Workers (PC-01, PC-02, PC-03)</option>
              </select>
            </div>

            {/* Epochs */}
            <div>
              <label className="block font-medium text-slate-400 mb-1">Epochs / Synchronizations</label>
              <input
                type="number"
                value={epochs}
                onChange={(e) => setEpochs(parseInt(e.target.value) || 1)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              />
            </div>

            {/* Train/Test Split */}
            <div>
              <label className="block font-medium text-slate-400 mb-1">Train/Test Split ratio</label>
              <select
                value={trainSplit}
                onChange={(e) => setTrainSplit(parseFloat(e.target.value))}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              >
                <option value={0.80}>80% Train / 20% Test</option>
                <option value={0.70}>70% Train / 30% Test</option>
                <option value={0.90}>90% Train / 10% Test</option>
              </select>
            </div>

            {/* Load Balancing Toggle */}
            <div className="flex items-center gap-2 pt-1">
              <input
                type="checkbox"
                id="load_bal"
                checked={loadBalancing}
                onChange={(e) => setLoadBalancing(e.target.checked)}
                className="rounded bg-slate-950 border-slate-800 text-brand-500 focus:ring-brand-500"
              />
              <label htmlFor="load_bal" className="text-slate-300 font-medium">Enable Dynamic Load Balancing</label>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3 bg-brand-600 hover:bg-brand-500 text-white font-semibold text-sm rounded-lg shadow-lg shadow-brand-600/20 flex items-center justify-center gap-2 transition disabled:opacity-50 mt-2"
            >
              <Play className="w-4 h-4 fill-white" />
              {loading ? 'Submitting Experiment...' : 'START DISTRIBUTED TRAINING'}
            </button>
          </form>
        </div>

        {/* Live Training Monitor */}
        <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-6">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <h3 className="text-base font-semibold text-slate-200 flex items-center gap-2">
              <Activity className="w-5 h-5 text-brand-400" />
              <span>Live Distributed Training Monitor</span>
            </h3>
            {isMLTask && <StatusBadge status={activeTask.status} />}
          </div>

          {!isMLTask ? (
            <div className="text-center py-16 text-slate-500">
              Configure parameters and click "START DISTRIBUTED TRAINING" to launch.
            </div>
          ) : (
            <div className="space-y-6">
              {/* Task Banner */}
              <div className="bg-slate-950 p-4 rounded-xl border border-slate-800 flex items-center justify-between text-xs font-mono">
                <div>
                  <span className="text-brand-400 font-bold">{activeTask.task_id}</span>: {activeTask.title}
                  <div className="text-slate-400 mt-0.5">Algorithm: <strong className="text-slate-200">{activeTask.algorithm}</strong> | Dataset: <strong className="text-slate-200">{activeTask.dataset_name}</strong></div>
                </div>
                {activeTask.status === 'COMPLETED' && (
                  <button
                    onClick={() => navigate('/results')}
                    className="px-3 py-1.5 bg-brand-600 hover:bg-brand-500 text-white font-sans font-semibold rounded-lg shadow text-xs"
                  >
                    View Model Results →
                  </button>
                )}
              </div>

              {/* Live Worker Progress Bars */}
              <div className="space-y-4">
                <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Per-Worker Training Progress</h4>
                
                {workers.map((w) => {
                  const prog = activeTask?.worker_progress?.[w.worker_id] ?? (activeTask.status === 'COMPLETED' ? 100 : 0);
                  return (
                    <div key={w.worker_id} className="bg-slate-950 p-4 rounded-xl border border-slate-800 space-y-2">
                      <div className="flex items-center justify-between text-xs">
                        <div className="flex items-center gap-2 font-mono font-bold text-slate-200">
                          <Cpu className="w-4 h-4 text-brand-400" />
                          <span>{w.worker_id} ({w.hostname})</span>
                        </div>
                        <StatusBadge status={w.status} />
                      </div>

                      <ProgressBar progress={prog} label={`Epoch Chunk Completion (${w.cpu_percent}% CPU)`} color="emerald" />
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
