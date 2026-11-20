import type { ImportTopologyResponse } from '../types/import';

const API_BASE = '/api';

export const importApi = {
  /**
   * Import an uploaded PNETLab (.unl) topology into the project.
   */
  async importUploadTopology(
    projectId: string,
    uploadId: string,
    overwrite: boolean = true
  ): Promise<ImportTopologyResponse> {
    const url = `${API_BASE}/projects/${projectId}/uploads/${uploadId}/import?overwrite=${overwrite}`;
    const res = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
    });

    if (!res.ok) {
      let errorMsg = 'Failed to import topology';
      try {
        const errorData = await res.json();
        errorMsg = errorData.detail || errorMsg;
      } catch {
        // use fallback
      }
      throw new Error(errorMsg);
    }

    return res.json();
  },
};

