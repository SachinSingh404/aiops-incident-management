export type AlertStatus = 'active' | 'resolved';

export interface Alert {
  id: number;
  fingerprint: string;
  source: string;
  summary: string;
  description: string | null;
  service_name: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  status: AlertStatus;
  occurrence_count: number;
  incident_id: number;
  request_id: string | null;
  trace_id: string | null;
  evidence_url: string | null;
  first_received_at: string;
  last_received_at: string;
  created_at: string;
  updated_at: string;
}

export interface AlertPage {
  items: Alert[];
  total: number;
  page: number;
  page_size: number;
}
