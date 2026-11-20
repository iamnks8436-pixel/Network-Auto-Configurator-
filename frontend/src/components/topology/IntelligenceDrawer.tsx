import React, { useState } from 'react';
import {
  Sparkles,
  ShieldCheck,
  X,
  RefreshCw,
  Lightbulb,
  ChevronDown,
  ChevronUp,
  Eye,
  EyeOff,
  Crosshair,
} from 'lucide-react';
import type {
  TopologyIntelligenceReport,
  IntelligenceFinding,
  FindingSeverity,
} from '../../types/intelligence';

interface IntelligenceDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  report: TopologyIntelligenceReport | null;
  isAnalyzing: boolean;
  onReanalyze: () => void;
  selectedFinding: IntelligenceFinding | null;
  onSelectFinding: (finding: IntelligenceFinding | null) => void;
}

export const IntelligenceDrawer: React.FC<IntelligenceDrawerProps> = ({
  isOpen,
  onClose,
  report,
  isAnalyzing,
  onReanalyze,
  selectedFinding,
  onSelectFinding,
}) => {
  const [filterSeverity, setFilterSeverity] = useState<string>('all');
  const [filterCategory, setFilterCategory] = useState<string>('all');
  const [showScoreBreakdown, setShowScoreBreakdown] = useState(false);

  if (!isOpen) return null;

  const findings = report?.findings || [];

  const filteredFindings = findings.filter((f) => {
    const matchSev = filterSeverity === 'all' || f.severity === filterSeverity;
    const matchCat = filterCategory === 'all' || f.category === filterCategory;
    return matchSev && matchCat;
  });

  const getScoreColor = (score: number) => {
    if (score >= 85) return { text: 'text-emerald-400', bg: 'bg-emerald-950/40', border: 'border-emerald-800/50', ring: 'ring-emerald-500/20' };
    if (score >= 70) return { text: 'text-cyan-400', bg: 'bg-cyan-950/40', border: 'border-cyan-800/50', ring: 'ring-cyan-500/20' };
    if (score >= 50) return { text: 'text-amber-400', bg: 'bg-amber-950/40', border: 'border-amber-800/50', ring: 'ring-amber-500/20' };
    return { text: 'text-rose-400', bg: 'bg-rose-950/40', border: 'border-rose-800/50', ring: 'ring-rose-500/20' };
  };

  const getSeverityBadge = (sev: FindingSeverity) => {
    switch (sev) {
      case 'critical':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-950/60 border border-rose-800/60 text-[10px] font-mono font-bold text-rose-300">
            <span className="w-1.5 h-1.5 rounded-full bg-rose-400 animate-pulse" />
            CRITICAL
          </span>
        );
      case 'high':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-950/60 border border-amber-800/60 text-[10px] font-mono font-bold text-amber-300">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
            HIGH
          </span>
        );
      case 'medium':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-yellow-950/40 border border-yellow-800/40 text-[10px] font-mono text-yellow-300">
            <span className="w-1.5 h-1.5 rounded-full bg-yellow-400" />
            MEDIUM
          </span>
        );
      case 'low':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-blue-950/40 border border-blue-800/40 text-[10px] font-mono text-blue-300">
            <span className="w-1.5 h-1.5 rounded-full bg-blue-400" />
            LOW
          </span>
        );
      case 'informational':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-zinc-800/40 border border-zinc-700/40 text-[10px] font-mono text-zinc-400">
            <span className="w-1.5 h-1.5 rounded-full bg-zinc-500" />
            INFO
          </span>
        );
    }
  };

  const scoreColor = report ? getScoreColor(report.overall_health_score) : getScoreColor(100);

  return (
    <div className="fixed inset-y-0 right-0 w-full max-w-lg bg-[#0e0e14] border-l border-[#242432] shadow-2xl z-50 flex flex-col select-none animate-in slide-in-from-right duration-200">
      {/* Header */}
      <div className="p-4 border-b border-[#20202a] flex items-center justify-between bg-[#0a0a0f]">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-xl bg-gradient-to-br from-emerald-500/20 to-cyan-500/20 border border-emerald-500/30 text-emerald-400">
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-xs font-mono font-bold text-zinc-100 uppercase tracking-wider flex items-center gap-2">
              <span>Network Topology Intelligence</span>
              <span className="px-1.5 py-0.2 rounded bg-cyan-950 text-cyan-300 border border-cyan-800/40 text-[9px]">
                Task 05
              </span>
            </h3>
            <p className="text-[10px] text-zinc-500 font-mono">
              Graph-based SPOF, Redundancy, Loop & Bottleneck Diagnostics
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={onReanalyze}
            disabled={isAnalyzing}
            title="Re-run intelligence analysis"
            className="p-1.5 rounded-lg hover:bg-[#181824] text-zinc-400 hover:text-zinc-200 transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${isAnalyzing ? 'animate-spin' : ''}`} />
          </button>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-[#181824] text-zinc-400 hover:text-zinc-200 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Content Area */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* Network Health Score Card */}
        {report && (
          <div className={`p-4 rounded-2xl ${scoreColor.bg} border ${scoreColor.border} space-y-3`}>
            <div className="flex items-start justify-between">
              <div>
                <p className="text-[10px] font-mono text-zinc-400 uppercase tracking-wider">
                  Network Health Score
                </p>
                <div className="flex items-baseline gap-2 mt-1">
                  <span className={`text-3xl font-extrabold font-mono ${scoreColor.text}`}>
                    {report.overall_health_score}
                  </span>
                  <span className="text-xs font-mono text-zinc-400">/ 100</span>
                  <span className={`ml-2 text-xs font-mono uppercase px-2 py-0.5 rounded-full border ${scoreColor.border} ${scoreColor.text} font-bold`}>
                    {report.score_breakdown.rating.replace('_', ' ')}
                  </span>
                </div>
              </div>

              <div className="text-right text-[11px] font-mono text-zinc-400 space-y-0.5">
                <p><span className="text-zinc-200 font-bold">{report.device_count}</span> devices</p>
                <p><span className="text-zinc-200 font-bold">{report.connection_count}</span> links</p>
                <p><span className="text-zinc-200 font-bold">{findings.length}</span> total findings</p>
              </div>
            </div>

            {/* Score Breakdown Accordion Toggle */}
            <div className="pt-2 border-t border-zinc-800/40">
              <button
                onClick={() => setShowScoreBreakdown(!showScoreBreakdown)}
                className="w-full flex items-center justify-between text-[11px] font-mono text-zinc-400 hover:text-zinc-200 transition-colors"
              >
                <span>Scoring Breakdown & Methodology</span>
                {showScoreBreakdown ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
              </button>

              {showScoreBreakdown && (
                <div className="mt-2.5 p-3 rounded-xl bg-[#09090d]/80 border border-[#202028] text-[11px] font-mono space-y-2 text-zinc-400">
                  <p className="text-zinc-300">{report.score_breakdown.explanation}</p>
                  <div className="grid grid-cols-2 gap-2 pt-1 border-t border-zinc-800/40 text-[10px]">
                    <div>Critical: <span className="text-rose-400 font-bold">-{report.score_breakdown.deductions_by_severity.critical || 0} pts</span></div>
                    <div>High: <span className="text-amber-400 font-bold">-{report.score_breakdown.deductions_by_severity.high || 0} pts</span></div>
                    <div>Medium: <span className="text-yellow-400 font-bold">-{report.score_breakdown.deductions_by_severity.medium || 0} pts</span></div>
                    <div>Low: <span className="text-blue-400 font-bold">-{report.score_breakdown.deductions_by_severity.low || 0} pts</span></div>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Severity Count Summary Strip */}
        {report && (
          <div className="grid grid-cols-5 gap-1.5 text-center font-mono">
            <button
              onClick={() => setFilterSeverity(filterSeverity === 'critical' ? 'all' : 'critical')}
              className={`p-2 rounded-xl border transition-all ${
                filterSeverity === 'critical'
                  ? 'bg-rose-950/60 border-rose-600 text-rose-300 ring-2 ring-rose-500/20'
                  : 'bg-[#121218] border-[#22222d] text-zinc-400 hover:border-rose-900/50'
              }`}
            >
              <p className="text-[9px] uppercase">Crit</p>
              <p className="text-sm font-bold text-rose-400 mt-0.5">{report.findings_by_severity.critical || 0}</p>
            </button>

            <button
              onClick={() => setFilterSeverity(filterSeverity === 'high' ? 'all' : 'high')}
              className={`p-2 rounded-xl border transition-all ${
                filterSeverity === 'high'
                  ? 'bg-amber-950/60 border-amber-600 text-amber-300 ring-2 ring-amber-500/20'
                  : 'bg-[#121218] border-[#22222d] text-zinc-400 hover:border-amber-900/50'
              }`}
            >
              <p className="text-[9px] uppercase">High</p>
              <p className="text-sm font-bold text-amber-400 mt-0.5">{report.findings_by_severity.high || 0}</p>
            </button>

            <button
              onClick={() => setFilterSeverity(filterSeverity === 'medium' ? 'all' : 'medium')}
              className={`p-2 rounded-xl border transition-all ${
                filterSeverity === 'medium'
                  ? 'bg-yellow-950/60 border-yellow-600 text-yellow-300 ring-2 ring-yellow-500/20'
                  : 'bg-[#121218] border-[#22222d] text-zinc-400 hover:border-yellow-900/50'
              }`}
            >
              <p className="text-[9px] uppercase">Med</p>
              <p className="text-sm font-bold text-yellow-400 mt-0.5">{report.findings_by_severity.medium || 0}</p>
            </button>

            <button
              onClick={() => setFilterSeverity(filterSeverity === 'low' ? 'all' : 'low')}
              className={`p-2 rounded-xl border transition-all ${
                filterSeverity === 'low'
                  ? 'bg-blue-950/60 border-blue-600 text-blue-300 ring-2 ring-blue-500/20'
                  : 'bg-[#121218] border-[#22222d] text-zinc-400 hover:border-blue-900/50'
              }`}
            >
              <p className="text-[9px] uppercase">Low</p>
              <p className="text-sm font-bold text-blue-400 mt-0.5">{report.findings_by_severity.low || 0}</p>
            </button>

            <button
              onClick={() => setFilterSeverity(filterSeverity === 'informational' ? 'all' : 'informational')}
              className={`p-2 rounded-xl border transition-all ${
                filterSeverity === 'informational'
                  ? 'bg-zinc-800/60 border-zinc-500 text-zinc-200'
                  : 'bg-[#121218] border-[#22222d] text-zinc-500 hover:border-zinc-700'
              }`}
            >
              <p className="text-[9px] uppercase">Info</p>
              <p className="text-sm font-bold text-zinc-300 mt-0.5">{report.findings_by_severity.informational || 0}</p>
            </button>
          </div>
        )}

        {/* Category Filter Chips */}
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 text-[10px] font-mono">
          <span className="text-zinc-500 shrink-0">Category:</span>
          {['all', 'redundancy', 'connectivity', 'loops_and_links', 'interfaces', 'design'].map((cat) => (
            <button
              key={cat}
              onClick={() => setFilterCategory(cat)}
              className={`px-2 py-0.5 rounded-md whitespace-nowrap transition-colors ${
                filterCategory === cat
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 font-bold'
                  : 'bg-[#14141c] text-zinc-400 hover:text-zinc-200 border border-[#232330]'
              }`}
            >
              {cat === 'all' ? 'All Categories' : cat.replace('_', ' ')}
            </button>
          ))}
        </div>

        {/* Active Highlight Banner */}
        {selectedFinding && (
          <div className="p-3 rounded-xl bg-cyan-950/30 border border-cyan-800/40 flex items-center justify-between text-xs font-mono">
            <div className="flex items-center gap-2 text-cyan-300">
              <Crosshair className="w-4 h-4 animate-spin" />
              <span>
                Highlighting {selectedFinding.affected_device_ids.length} device(s) on canvas
              </span>
            </div>
            <button
              onClick={() => onSelectFinding(null)}
              className="text-[11px] underline text-zinc-400 hover:text-zinc-100"
            >
              Clear Highlight
            </button>
          </div>
        )}

        {/* Findings List */}
        <div className="space-y-3">
          {isAnalyzing ? (
            <div className="py-16 text-center text-zinc-500 font-mono text-xs">
              <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-3 text-emerald-400" />
              Executing NetworkX graph analysis & intelligence heuristics...
            </div>
          ) : filteredFindings.length > 0 ? (
            filteredFindings.map((finding) => {
              const isSelected = selectedFinding?.id === finding.id;

              return (
                <div
                  key={finding.id}
                  onClick={() => onSelectFinding(isSelected ? null : finding)}
                  className={`p-4 rounded-xl border transition-all cursor-pointer text-xs font-mono space-y-2.5 ${
                    isSelected
                      ? 'bg-[#151522] border-cyan-500 ring-2 ring-cyan-500/30'
                      : 'bg-[#121218] border-[#22222e] hover:border-[#333344] hover:bg-[#161620]'
                  }`}
                >
                  {/* Card Header */}
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        {getSeverityBadge(finding.severity)}
                        <span className="text-[10px] text-zinc-500 uppercase">
                          {finding.category.replace('_', ' ')}
                        </span>
                      </div>
                      <h4 className="font-bold text-zinc-100 text-xs leading-snug">
                        {finding.title}
                      </h4>
                    </div>

                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectFinding(isSelected ? null : finding);
                      }}
                      title={isSelected ? 'Clear canvas highlight' : 'Highlight on canvas'}
                      className={`p-1.5 rounded-lg border transition-colors ${
                        isSelected
                          ? 'bg-cyan-500 text-zinc-950 border-cyan-400 font-bold'
                          : 'bg-[#181824] text-zinc-400 border-[#252538] hover:text-cyan-300'
                      }`}
                    >
                      {isSelected ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                    </button>
                  </div>

                  {/* Description */}
                  <p className="text-[11px] text-zinc-400 leading-relaxed">
                    {finding.description}
                  </p>

                  {/* Affected Entities Pills */}
                  {finding.affected_device_ids.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      <span className="text-[10px] text-zinc-500">Affected:</span>
                      {finding.affected_device_ids.map((devId) => (
                        <span
                          key={devId}
                          className="px-2 py-0.5 rounded bg-[#1c1c28] border border-[#29293a] text-[10px] text-cyan-300 font-bold"
                        >
                          {devId}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Evidence Box */}
                  {finding.evidence.length > 0 && (
                    <div className="p-2 rounded-lg bg-[#0c0c12] border border-[#1e1e28] space-y-1 text-[10px] text-zinc-400">
                      <p className="text-[9px] uppercase tracking-wider text-zinc-500 font-bold">Factual Evidence:</p>
                      <ul className="space-y-0.5 list-disc list-inside">
                        {finding.evidence.map((ev, idx) => (
                          <li key={idx} className="truncate">{ev}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Remediation Box */}
                  <div className="p-2.5 rounded-lg bg-emerald-950/20 border border-emerald-900/30 flex items-start gap-2 text-[11px] text-emerald-300">
                    <Lightbulb className="w-4 h-4 shrink-0 text-emerald-400 mt-0.5" />
                    <div>
                      <p className="text-[9px] font-bold uppercase text-emerald-400">Recommended Action:</p>
                      <p className="mt-0.5 leading-snug">{finding.recommended_remediation}</p>
                    </div>
                  </div>
                </div>
              );
            })
          ) : (
            <div className="py-16 text-center text-zinc-500 font-mono text-xs space-y-2">
              <ShieldCheck className="w-8 h-8 text-emerald-400 mx-auto" />
              <p className="font-bold text-zinc-300">No Findings in Selected Filter</p>
              <p className="text-[11px] text-zinc-500">
                {findings.length === 0
                  ? 'Your topology satisfies all structural redundancy and connectivity checks.'
                  : 'Try selecting "All Categories" or another severity level.'}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
