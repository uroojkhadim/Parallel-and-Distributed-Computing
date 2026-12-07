import React, { useState, useEffect } from 'react';
import { fetchDatasets, fetchDatasetSummary, uploadDataset } from '../services/api';
import { Database, Upload, FileText, CheckCircle2, AlertCircle } from 'lucide-react';

export const Datasets = () => {
  const [datasetsList, setDatasetsList] = useState([]);
  const [selectedDataset, setSelectedDataset] = useState('student_performance.csv');
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadDatasets();
  }, []);

  const loadDatasets = async () => {
    try {
      const data = await fetchDatasets();
      setDatasetsList(data.datasets || []);
      if (data.datasets && data.datasets.length > 0) {
        loadSummary(data.datasets[0].name);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const loadSummary = async (name) => {
    setSelectedDataset(name);
    setLoading(true);
    try {
      const sum = await fetchDatasetSummary(name);
      setSummary(sum);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);
    try {
      await uploadDataset(formData);
      alert(`Uploaded ${file.name} successfully!`);
      loadDatasets();
    } catch (err) {
      alert('Upload failed: ' + err.message);
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-100 tracking-tight">Dataset Management</h2>
          <p className="text-slate-400 text-sm">Inspect schemas, row counts, data types, and upload CSV datasets for training</p>
        </div>

        <div>
          <label className="px-4 py-2.5 bg-brand-600 hover:bg-brand-500 text-white text-xs font-semibold rounded-lg shadow-lg cursor-pointer flex items-center gap-2 transition">
            <Upload className="w-4 h-4" />
            Upload CSV Dataset
            <input type="file" accept=".csv" onChange={handleFileUpload} className="hidden" />
          </label>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Datasets List */}
        <div className="lg:col-span-1 bg-slate-900 border border-slate-800 rounded-xl p-4 shadow-lg space-y-3">
          <h3 className="text-sm font-semibold text-slate-200 border-b border-slate-800 pb-3 flex items-center gap-2">
            <Database className="w-4 h-4 text-brand-400" />
            <span>Available CSV Datasets</span>
          </h3>

          <div className="space-y-2">
            {datasetsList.map((d) => (
              <div
                key={d.name}
                onClick={() => loadSummary(d.name)}
                className={`p-3 rounded-lg border text-xs cursor-pointer transition flex items-center justify-between ${
                  selectedDataset === d.name
                    ? 'bg-brand-500/10 border-brand-500/40 text-slate-100'
                    : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:border-slate-700'
                }`}
              >
                <div className="font-mono font-medium text-slate-200">{d.name}</div>
                <span className="font-mono text-slate-500">{d.size_mb} MB</span>
              </div>
            ))}
          </div>
        </div>

        {/* Dataset Schema & Inspection */}
        <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-6">
          {!summary ? (
            <div className="text-center py-12 text-slate-500">Loading dataset summary...</div>
          ) : (
            <>
              <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                <h3 className="text-lg font-bold text-slate-100 font-mono">{summary.name}</h3>
                <div className="flex items-center gap-4 text-xs font-mono text-slate-400">
                  <div>Rows: <strong className="text-brand-400">{summary.rows?.toLocaleString()}</strong></div>
                  <div>Cols: <strong className="text-blue-400">{summary.columns}</strong></div>
                </div>
              </div>

              {/* Data Preview Table */}
              <div>
                <h4 className="text-xs font-semibold text-slate-400 mb-2 uppercase tracking-wider">Top 10 Rows Preview</h4>
                <div className="bg-slate-950 rounded-lg border border-slate-800 overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="text-slate-400 border-b border-slate-800 font-mono bg-slate-900/60">
                      <tr>
                        {summary.column_names?.map(c => (
                          <th key={c} className="p-2.5 whitespace-nowrap">{c}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800 text-slate-300 font-mono">
                      {summary.preview?.map((row, rIdx) => (
                        <tr key={rIdx} className="hover:bg-slate-900/30">
                          {summary.column_names?.map(c => (
                            <td key={c} className="p-2.5 whitespace-nowrap">{row[c]}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
