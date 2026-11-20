import type { TopologyIntelligenceReport } from '../types/intelligence';
import type { UNTMTopology } from '../types/untm';

const API_BASE = '/api';

export const intelligenceApi = {
  /**
   * Run Network Intelligence Engine on an existing project's stored topology.
   */
  async analyzeProject(projectId: string): Promise<TopologyIntelligenceReport> {
    const res = await fetch(`${API_BASE}/projects/${projectId}/analyze`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    if (!res.ok) {
      let errorMsg = 'Failed to analyze project topology';
      try {
        const errorData = await res.json();
        errorMsg = errorData.detail || errorMsg;
      } catch {
        // fallback
      }
      throw new Error(errorMsg);
    }

    return res.json();
  },

  /**
   * Run Network Intelligence Engine on a raw / in-memory UNTM topology.
   */
  async analyzeRawTopology(topology: UNTMTopology): Promise<TopologyIntelligenceReport> {
    const res = await fetch(`${API_BASE}/topology/analyze`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(topology),
    });

    if (!res.ok) {
      let errorMsg = 'Failed to analyze topology';
      try {
        const errorData = await res.json();
        errorMsg = errorData.detail || errorMsg;
      } catch {
        // fallback
      }
      throw new Error(errorMsg);
    }

    return res.json();
  },
};

