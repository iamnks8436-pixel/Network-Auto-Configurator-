export interface UploadItem {
  id: string;
  project_id: string;
  original_filename: string;
  file_extension: string;
  mime_type: string;
  file_size: number;
  created_at: string;
  status: string;
}

export type AcceptedExtension = 'png' | 'jpg' | 'jpeg' | 'unl' | 'pkt';

export const ACCEPTED_EXTENSIONS: AcceptedExtension[] = ['png', 'jpg', 'jpeg', 'unl', 'pkt'];

export const ACCEPTED_MIME_TYPES = [
  'image/png',
  'image/jpeg',
  'application/xml',
  'text/xml',
  'application/octet-stream',
];

