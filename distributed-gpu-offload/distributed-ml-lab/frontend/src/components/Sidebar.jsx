import React from 'react';
import { NavLink } from 'react-router-dom';
import { 
  LayoutDashboard, 
  Cpu, 
  ListTodo, 
  Calculator, 
  BrainCircuit, 
  BarChart3, 
  Award, 
  Database, 
  BookOpen, 
  Settings 
} from 'lucide-react';

export const Sidebar = () => {
  const links = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/workers', label: 'Workers', icon: Cpu },
    { to: '/tasks', label: 'Task Queue', icon: ListTodo },
    { to: '/basic-demo', label: 'Basic Calculation', icon: Calculator },
    { to: '/ml-experiments', label: 'ML Training', icon: BrainCircuit },
    { to: '/comparison', label: '1 vs 2 vs 3 PC', icon: BarChart3 },
    { to: '/results', label: 'Results & Accuracy', icon: Award },
    { to: '/datasets', label: 'Datasets', icon: Database },
    { to: '/how-it-works', label: 'How It Works', icon: BookOpen },
    { to: '/settings', label: 'Settings', icon: Settings },
  ];

  return (
    <aside className="w-64 bg-slate-900 border-r border-slate-800 flex flex-col justify-between py-4 min-h-[calc(100vh-4rem)]">
      <nav className="space-y-1 px-3">
        {links.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-all ${
                isActive
                  ? 'bg-brand-500/10 text-brand-400 border border-brand-500/20 font-semibold'
                  : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
              }`
            }
          >
            <Icon className="w-4 h-4" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="px-4 py-3 mx-3 bg-slate-950/60 rounded-xl border border-slate-800 text-xs text-slate-400 space-y-1">
        <div className="font-semibold text-slate-300">P&DC Lab Platform</div>
        <p className="text-[11px] text-slate-500">CSC-334 Parallel & Distributed Computing</p>
      </div>
    </aside>
  );
};
