import type { UNTMTopology, ValidationResult } from './untm';

export interface ImportTopologyResponse {
  status: 'success' | 'warning' | 'error';
  project_id: string;
  upload_id: string;
  device_count: number;
  connection_count: number;
  topology: UNTMTopology;
  validation_result: ValidationResult;
  warnings: string[];
  unsupported_features: string[];
}

