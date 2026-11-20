import React from 'react';

interface StatusBadgeProps {
  status: string;
  type?: 'status' | 'type';
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status, type = 'status' }) => {
  const getColors = () => {
    const s = status.toLowerCase();
    if (type === 'type') {
      switch (s) {
        case 'screenshot':
          return 'bg-purple-950/60 text-purple-300 border-purple-800/50';
        case 'pnetlab':
          return 'bg-cyan-950/60 text-cyan-300 border-cyan-800/50';
        case 'packet_tracer':
          return 'bg-blue-950/60 text-blue-300 border-blue-800/50';
        default:
          return 'bg-zinc-800/60 text-zinc-300 border-zinc-700/50';
      }
    }

    switch (s) {
      case 'ready':
      case 'healthy':
      case 'configured':
        return 'bg-emerald-950/60 text-emerald-400 border-emerald-800/50';
      case 'recognized':
        return 'bg-blue-950/60 text-blue-400 border-blue-800/50';
      case 'draft':
        return 'bg-amber-950/60 text-amber-400 border-amber-800/50';
      case 'offline':
      case 'error':
        return 'bg-rose-950/60 text-rose-400 border-rose-800/50';
      default:
        return 'bg-zinc-800/60 text-zinc-400 border-zinc-700/50';
    }
  };

  const formatText = (text: string) => {
    return text.replace('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  };

  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-mono font-medium border ${getColors()}`}
    >
      <span className="w-1.5 h-1.5 rounded-full bg-current mr-1.5 opacity-80" />
      {formatText(status)}
    </span>
  );
};

