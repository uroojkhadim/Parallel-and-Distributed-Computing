import React, { useState } from 'react';
import { Settings as SettingsIcon, Save, RefreshCw } from 'lucide-react';

export const Settings = () => {
  const [host, setHost] = useState('0.0.0.0');
  const [httpPort, setHttpPort] = useState(8000);
  const [tcpPort, setTcpPort] = useState(5000);
  const [token, setToken] = useState('dist_ml_lab_secret_2026');
  const [devMode, setDevMode] = useState(true);

  const handleSave = (e) => {
    e.preventDefault();
    alert('Settings updated successfully!');
  };

  return (
    <div className="space-y-8 max-w-3xl">
      <div>
        <h2 className="text-2xl font-bold text-slate-100 tracking-tight">Platform Configuration</h2>
        <p className="text-slate-400 text-sm">Configure Coordinator LAN IP, socket ports, authentication secret, and execution mode</p>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-lg space-y-6">
        <h3 className="text-base font-semibold text-slate-200 border-b border-slate-800 pb-3 flex items-center gap-2">
          <SettingsIcon className="w-5 h-5 text-brand-400" />
          <span>Coordinator Server Settings</span>
        </h3>

        <form onSubmit={handleSave} className="space-y-4 text-xs">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block font-medium text-slate-400 mb-1">Coordinator Listen Host</label>
              <input
                type="text"
                value={host}
                onChange={(e) => setHost(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="block font-medium text-slate-400 mb-1">Shared Auth Secret Token</label>
              <input
                type="text"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="block font-medium text-slate-400 mb-1">Web HTTP Port</label>
              <input
                type="number"
                value={httpPort}
                onChange={(e) => setHttpPort(parseInt(e.target.value))}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="block font-medium text-slate-400 mb-1">Worker TCP Socket Port</label>
              <input
                type="number"
                value={tcpPort}
                onChange={(e) => setTcpPort(parseInt(e.target.value))}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-slate-100 font-mono focus:border-brand-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="pt-2 border-t border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="dev_mode"
                checked={devMode}
                onChange={(e) => setDevMode(e.target.checked)}
                className="rounded bg-slate-950 border-slate-800 text-brand-500"
              />
              <label htmlFor="dev_mode" className="text-slate-300 font-medium">Development Mode (Local multi-process testing)</label>
            </div>

            <button
              type="submit"
              className="px-4 py-2 bg-brand-600 hover:bg-brand-500 text-white font-semibold text-xs rounded-lg shadow-lg flex items-center gap-2 transition"
            >
              <Save className="w-4 h-4" />
              Save Configuration
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
