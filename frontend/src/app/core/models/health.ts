export interface HealthResponse {
  application_name: string;
  status: 'ok';
  api_version: string;
}

export type ConnectionStatus = 'checking' | 'connected' | 'unavailable';
