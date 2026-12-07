import React from 'react';

export const ProgressBar = ({ progress = 0, label, color = 'emerald' }) => {
  const rounded = Math.min(100, Math.max(0, Math.round(progress)));
  
  const colorMap = {
    emerald: 'bg-emerald-500',
    blue: 'bg-blue-500',
    amber: 'bg-amber-500',
    purple: 'bg-purple-500',
  };

  const bgClass = colorMap[color] || 'bg-emerald-500';

  return (
    <div className="w-full">
      {label && (
        <div className="flex justify-between items-center text-xs text-slate-400 mb-1">
          <span>{label}</span>
          <span className="font-mono font-semibold text-slate-200">{rounded}%</span>
        </div>
      )}
      <div className="w-full h-2.5 bg-slate-800 rounded-full overflow-hidden p-0.5 border border-slate-700/50">
        <div 
          className={`h-full ${bgClass} rounded-full transition-all duration-300 ease-out`}
          style={{ width: `${rounded}%` }}
        />
      </div>
    </div>
  );
};
