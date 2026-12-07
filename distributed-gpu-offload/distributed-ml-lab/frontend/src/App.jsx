import React from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { SocketProvider } from './context/SocketContext';
import { Header } from './components/Header';
import { Sidebar } from './components/Sidebar';

import { Dashboard } from './pages/Dashboard';
import { Workers } from './pages/Workers';
import { Tasks } from './pages/Tasks';
import { BasicDemo } from './pages/BasicDemo';
import { MLExperiments } from './pages/MLExperiments';
import { Comparison } from './pages/Comparison';
import { Results } from './pages/Results';
import { Datasets } from './pages/Datasets';
import { HowItWorks } from './pages/HowItWorks';
import { Settings } from './pages/Settings';

export function App() {
  return (
    <SocketProvider>
      <Router>
        <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
          <Header />
          <div className="flex flex-1">
            <Sidebar />
            <main className="flex-1 p-8 overflow-y-auto">
              <Routes>
                <Route path="/" element={<Dashboard />} />
                <Route path="/workers" element={<Workers />} />
                <Route path="/tasks" element={<Tasks />} />
                <Route path="/basic-demo" element={<BasicDemo />} />
                <Route path="/ml-experiments" element={<MLExperiments />} />
                <Route path="/comparison" element={<Comparison />} />
                <Route path="/results" element={<Results />} />
                <Route path="/datasets" element={<Datasets />} />
                <Route path="/how-it-works" element={<HowItWorks />} />
                <Route path="/settings" element={<Settings />} />
              </Routes>
            </main>
          </div>
        </div>
      </Router>
    </SocketProvider>
  );
}

export default App;
