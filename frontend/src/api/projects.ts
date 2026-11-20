import { apiFetch } from './client';
import type { Project, ProjectCreateInput, DashboardSummary, HealthStatus } from '../types/project';
import type { UNTMTopology, ValidationResult } from '../types/untm';

export const nacApi = {
  getHealth: async (): Promise<HealthStatus> => {
    return apiFetch<HealthStatus>('/api/health');
  },

  getDashboardSummary: async (): Promise<DashboardSummary> => {
    return apiFetch<DashboardSummary>('/api/projects/summary/dashboard');
  },

  getProjects: async (): Promise<Project[]> => {
    return apiFetch<Project[]>('/api/projects');
  },

  getProject: async (id: string): Promise<Project> => {
    return apiFetch<Project>(`/api/projects/${id}`);
  },

  createProject: async (data: ProjectCreateInput): Promise<Project> => {
    return apiFetch<Project>('/api/projects', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  },

  updateProject: async (id: string, data: Partial<Project>): Promise<Project> => {
    return apiFetch<Project>(`/api/projects/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  },

  deleteProject: async (id: string): Promise<void> => {
    return apiFetch<void>(`/api/projects/${id}`, {
      method: 'DELETE',
    });
  },

  validateTopology: async (topology: UNTMTopology): Promise<ValidationResult> => {
    return apiFetch<ValidationResult>('/api/topology/validate', {
      method: 'POST',
      body: JSON.stringify(topology),
    });
  },

  validateProjectTopology: async (projectId: string): Promise<ValidationResult> => {
    return apiFetch<ValidationResult>(`/api/projects/${projectId}/validate`);
  },
};
