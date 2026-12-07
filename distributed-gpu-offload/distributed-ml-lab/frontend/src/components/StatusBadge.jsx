import React from 'react';

export const StatusBadge = ({ status }) => {
  let badgeStyle = "bg-slate-800 text-slate-300 border-slate-700";
  let dotStyle = "bg-slate-400";
  const label = status ? status.toUpperCase() : "UNKNOWN";

  if (label === 'ONLINE') {
    badgeStyle = "bg-emerald-500/10 text-emerald-400 border-emerald-500/20";
    dotStyle = "bg-emerald-500 animate-pulse";
  } else if (label === 'BUSY' || label === 'RUNNING') {
    badgeStyle = "bg-amber-500/10 text-amber-400 border-amber-500/20";
    dotStyle = "bg-amber-500 animate-spin";
  } else if (label === 'OFFLINE' || label === 'FAILED') {
    badgeStyle = "bg-rose-500/10 text-rose-400 border-rose-500/20";
    dotStyle = "bg-rose-500";
  } else if (label === 'COMPLETED') {
    badgeStyle = "bg-blue-500/10 text-blue-400 border-blue-500/20";
    dotStyle = "bg-blue-500";
  } else if (label === 'QUEUED') {
    badgeStyle = "bg-purple-500/10 text-purple-400 border-purple-500/20";
    dotStyle = "bg-purple-500";
  }

  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${badgeStyle}`}>
      <span className={`w-2 h-2 rounded-full ${dotStyle}`} />
      {label}
    </span>
  );
};
