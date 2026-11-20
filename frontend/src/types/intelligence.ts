export type FindingSeverity = 'critical' | 'high' | 'medium' | 'low' | 'informational';

export type FindingCategory = 'connectivity' | 'redundancy' | 'loops_and_links' | 'interfaces' | 'design';

export type FindingConfidence = 'high' | 'medium' | 'low';

export interface IntelligenceFinding {
  id: string;
  rule_id: string;
  title: string;
  description: string;
  severity: FindingSeverity;
  category: FindingCategory;
  affected_device_ids: string[];
  affected_connection_ids: string[];
  evidence: string[];
  recommended_remediation: string;
  confidence: FindingConfidence;
}

export interface HealthScoreBreakdown {
  base_score: number;
  total_deductions: number;
  deductions_by_severity: Record<string, number>;
  rating: 'optimal' | 'good' | 'needs_review' | 'critical_risks' | 'empty_topology';
  explanation: string;
}

export interface TopologyIntelligenceReport {
  project_id: string;
  analysis_timestamp: string;
  analysis_status: 'completed' | 'empty_topology' | 'invalid_topology' | 'partial';
  device_count: number;
  connection_count: number;
  overall_health_score: number;
  score_breakdown: HealthScoreBreakdown;
  findings_by_severity: {
    critical: number;
    high: number;
    medium: number;
    low: number;
    informational: number;
  };
  findings: IntelligenceFinding[];
  recommendations: string[];
  analysis_limitations: string[];
}

