import React from 'react';
import type { LucideIcon } from 'lucide-react';

interface StatCardProps {
  title: string;
  value: number | string;
  subtitle?: string;
  icon: LucideIcon;
  accent?: 'emerald' | 'cyan' | 'indigo' | 'amber';
}

export const StatCard: React.FC<StatCardProps> = ({
  title,
  value,
  subtitle,
  icon: Icon,
  accent = 'emerald',
}) => {
  const accentStyles = {
    emerald: 'text-emerald-400 group-hover:border-emerald-500/40 bg-emerald-500/10',
    cyan: 'text-cyan-400 group-hover:border-cyan-500/40 bg-cyan-500/10',
    indigo: 'text-indigo-400 group-hover:border-indigo-500/40 bg-indigo-500/10',
    amber: 'text-amber-400 group-hover:border-amber-500/40 bg-amber-500/10',
  }[accent];

  return (
    <div className="group relative bg-[#111115] border border-[#23232b] rounded-xl p-5 hover:border-[#383844] transition-all duration-200">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs font-medium text-zinc-400 tracking-wider uppercase font-mono">{title}</p>
          <p className="text-3xl font-bold text-zinc-100 mt-2 font-mono tracking-tight">{value}</p>
          {subtitle && <p className="text-xs text-zinc-500 mt-1">{subtitle}</p>}
        </div>
        <div className={`p-3 rounded-lg border border-[#23232b] ${accentStyles}`}>
          <Icon className="w-6 h-6" />
        </div>
      </div>
      <div className="absolute inset-x-0 bottom-0 h-0.5 bg-gradient-to-r from-transparent via-[#2d2d38] to-transparent opacity-0 group-hover:opacity-100 transition-opacity" />
    </div>
  );
};
