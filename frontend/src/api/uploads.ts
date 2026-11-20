import { apiFetch } from './client';
import type { UploadItem } from '../types/upload';

const BASE_URL = import.meta.env.VITE_API_URL || '';

export const uploadApi = {
  /**
   * Upload a file with real-time progress tracking.
   */
  uploadFile: (
    projectId: string,
    file: File,
    onProgress?: (percent: number) => void
  ): Promise<UploadItem> => {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      const formData = new FormData();
      formData.append('file', file);

      xhr.open('POST', `${BASE_URL}/api/projects/${projectId}/uploads`);

      if (xhr.upload && onProgress) {
        xhr.upload.onprogress = (event) => {
          if (event.lengthComputable) {
            const percentComplete = Math.round((event.loaded / event.total) * 100);
            onProgress(percentComplete);
          }
        };
      }

      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            const data: UploadItem = JSON.parse(xhr.responseText);
            resolve(data);
          } catch {
            reject(new Error('Failed to parse server response'));
          }
        } else {
          let errorMsg = `Upload failed with status ${xhr.status}`;
          try {
            const errData = JSON.parse(xhr.responseText);
            if (errData.detail) {
              errorMsg = errData.detail;
            }
          } catch {
            // Use default errorMsg
          }
          reject(new Error(errorMsg));
        }
      };

      xhr.onerror = () => {
        reject(new Error('Network error occurred during file upload'));
      };

      xhr.send(formData);
    });
  },

  /**
   * List all uploads for a project.
   */
  getProjectUploads: (projectId: string): Promise<UploadItem[]> => {
    return apiFetch<UploadItem[]>(`/api/projects/${projectId}/uploads`);
  },

  /**
   * Fetch single upload metadata.
   */
  getUploadMetadata: (uploadId: string): Promise<UploadItem> => {
    return apiFetch<UploadItem>(`/api/uploads/${uploadId}`);
  },

  /**
   * Delete an upload and its stored file.
   */
  deleteUpload: (uploadId: string): Promise<void> => {
    return apiFetch<void>(`/api/uploads/${uploadId}`, {
      method: 'DELETE',
    });
  },
};

