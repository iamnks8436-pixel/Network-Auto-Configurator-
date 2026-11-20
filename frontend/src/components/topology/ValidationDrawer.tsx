import React, { useState } from 'react';
import {
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Info,
  Lightbulb,
  X,
  RefreshCw,
  ShieldCheck,
  ShieldAlert,
} from 'lucide-react';
import type { ValidationResult, ValidationSeverity } from '../../types/untm';

interface ValidationDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  result: ValidationResult | null;
  isValidating: boolean;
  onRevalidate: () => void;
}

export const ValidationDrawer: React.FC<ValidationDrawerProps> = ({
  isOpen,
  onClose,
  result,
  isValidating,
  onRevalidate,
}) => {
  const [filterSeverity, setFilterSeverity] = useState<string>('all');

  if (!isOpen) return null;

  const filteredIssues = result?.issues.filter((issue) => {
    if (filterSeverity === 'all') return true;
    return issue.severity === filterSeverity;
  }) || [];

  const getSeverityBadge = (sev: ValidationSeverity) => {
    switch (sev) {
      case 'error':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-950/50 border border-rose-800/50 text-[10px] font-mono text-rose-300">
            <XCircle className="w-3 h-3 text-rose-400" />
            ERROR
          </span>
        );
      case 'warning':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-950/50 border border-amber-800/50 text-[10px] font-mono text-amber-300">
            <AlertTriangle className="w-3 h-3 text-amber-400" />
            WARNING
          </span>
        );
      case 'info':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-cyan-950/50 border border-cyan-800/50 text-[10px] font-mono text-cyan-300">
            <Info className="w-3 h-3 text-cyan-400" />
            INFO
          </span>
        );
    }
  };

  return (
    <div className="fixed inset-y-0 right-0 w-full max-w-md bg-[#0e0e13] border-l border-[#23232c] shadow-2xl z-50 flex flex-col">
      {/* Header */}
      <div className="p-4 border-b border-[#202028] flex items-center justify-between bg-[#0a0a0d]">
        <div className="flex items-center gap-2">
          {result?.is_valid ? (
            <ShieldCheck className="w-5 h-5 text-emerald-400" />
          ) : (
            <ShieldAlert className="w-5 h-5 text-rose-400" />
          )}
          <div>
            <h3 className="text-xs font-mono font-bold text-zinc-100 uppercase tracking-wider">
              Topology Validation Engine
            </h3>
            <p className="text-[10px] text-zinc-500 font-mono">Deterministic NetworkX & Rule Checks</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={onRevalidate}
            disabled={isValidating}
            title="Re-run validation"
            className="p-1.5 rounded hover:bg-[#181822] text-zinc-400 hover:text-zinc-200 transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${isValidating ? 'animate-spin' : ''}`} />
          </button>
          <button
            onClick={onClose}
            className="p-1.5 rounded hover:bg-[#181822] text-zinc-400 hover:text-zinc-200 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Status Summary Banner */}
      <div className="p-4 border-b border-[#202028]">
        {isValidating ? (
          <div className="p-3 rounded-lg bg-[#14141a] border border-[#23232c] flex items-center gap-2 text-xs font-mono text-zinc-400">
            <RefreshCw className="w-4 h-4 animate-spin text-emerald-400" />
            <span>Analyzing network graph & addressing plans...</span>
          </div>
        ) : result?.is_valid ? (
          <div className="p-3 rounded-lg bg-emerald-950/20 border border-emerald-500/30 flex items-start gap-2.5">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
            <div className="text-xs">
              <p className="font-semibold text-emerald-300 font-mono">Topology Structurally Valid</p>
              <p className="text-[11px] text-zinc-400 mt-0.5">
                0 critical errors found. {result.total_warnings} warning(s) flagged.
              </p>
            </div>
          </div>
        ) : (
          <div className="p-3 rounded-lg bg-rose-950/20 border border-rose-500/30 flex items-start gap-2.5">
            <XCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
            <div className="text-xs">
              <p className="font-semibold text-rose-300 font-mono">
                {result?.total_errors} Critical Validation Error(s)
              </p>
              <p className="text-[11px] text-zinc-400 mt-0.5">
                Topology must resolve critical errors for safe configuration generation.
              </p>
            </div>
          </div>
        )}

        {/* Severity Metrics */}
        {result && (
          <div className="grid grid-cols-3 gap-2 mt-3 text-center font-mono">
            <div className="p-2 rounded bg-[#121217] border border-[#22222a]">
              <p className="text-[10px] text-zinc-500">Errors</p>
              <p className="text-base font-bold text-rose-400">{result.total_errors}</p>
            </div>
            <div className="p-2 rounded bg-[#121217] border border-[#22222a]">
              <p className="text-[10px] text-zinc-500">Warnings</p>
              <p className="text-base font-bold text-amber-400">{result.total_warnings}</p>
            </div>
            <div className="p-2 rounded bg-[#121217] border border-[#22222a]">
              <p className="text-[10px] text-zinc-500">Info</p>
              <p className="text-base font-bold text-cyan-400">{result.total_info}</p>
            </div>
          </div>
        )}
      </div>

      {/* Filter Tabs */}
      <div className="px-4 py-2 border-b border-[#202028] flex items-center gap-1.5 text-xs font-mono">
        <button
          onClick={() => setFilterSeverity('all')}
          className={`px-2.5 py-1 rounded transition-colors ${
            filterSeverity === 'all'
              ? 'bg-[#1c1c24] text-zinc-100 font-semibold'
              : 'text-zinc-500 hover:text-zinc-300'
          }`}
        >
          All ({result?.issues.length || 0})
        </button>
        <button
          onClick={() => setFilterSeverity('error')}
          className={`px-2.5 py-1 rounded transition-colors ${
            filterSeverity === 'error'
              ? 'bg-rose-950/40 text-rose-300 font-semibold'
              : 'text-zinc-500 hover:text-zinc-300'
          }`}
        >
          Errors ({result?.total_errors || 0})
        </button>
        <button
          onClick={() => setFilterSeverity('warning')}
          className={`px-2.5 py-1 rounded transition-colors ${
            filterSeverity === 'warning'
              ? 'bg-amber-950/40 text-amber-300 font-semibold'
              : 'text-zinc-500 hover:text-zinc-300'
          }`}
        >
          Warnings ({result?.total_warnings || 0})
        </button>
      </div>

      {/* Issues List */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {filteredIssues.length > 0 ? (
          filteredIssues.map((issue, idx) => (
            <div
              key={`${issue.code}-${idx}`}
              className="p-3.5 rounded-lg bg-[#121217] border border-[#202028] space-y-2 hover:border-[#2f2f3a] transition-colors"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs font-bold text-zinc-200 truncate">
                  {issue.code}
                </span>
                {getSeverityBadge(issue.severity)}
              </div>

              <p className="text-xs text-zinc-300 leading-relaxed font-sans">{issue.message}</p>

              {/* Related IDs */}
              {(issue.related_device_ids.length > 0 || issue.related_connection_ids.length > 0) && (
                <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[10px] font-mono text-zinc-500">
                  <span>Related:</span>
                  {issue.related_device_ids.map((id) => (
                    <span key={id} className="px-1.5 py-0.5 rounded bg-[#1a1a24] text-zinc-300">
                      dev:{id}
                    </span>
                  ))}
                  {issue.related_connection_ids.map((id) => (
                    <span key={id} className="px-1.5 py-0.5 rounded bg-[#1a1a24] text-zinc-300">
                      conn:{id}
                    </span>
                  ))}
                </div>
              )}

              {/* Suggested Correction */}
              {issue.suggested_correction && (
                <div className="mt-1 p-2 rounded bg-[#09090c] border border-[#1b1b22] flex items-start gap-2 text-[11px] text-zinc-400">
                  <Lightbulb className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                  <span>{issue.suggested_correction}</span>
                </div>
              )}
            </div>
          ))
        ) : (
          <div className="py-16 text-center text-zinc-500 space-y-2">
            <CheckCircle2 className="w-8 h-8 text-emerald-400 mx-auto opacity-70" />
            <p className="text-xs font-mono text-zinc-300">No issues found in this category</p>
          </div>
        )}
      </div>
    </div>
  );
};

