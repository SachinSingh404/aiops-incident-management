import { Alert } from './alert';

export interface IncidentTraceEvidence {
  trace_id: string;
  tempo_url: string;
}

export interface IncidentEvidenceLinks {
  service_dashboard_url: string;
  loki_url: string | null;
  metrics_url: string | null;
  traces: IncidentTraceEvidence[];
}

export interface IncidentEvidence {
  incident_id: number;
  service_name: string | null;
  window_start: string;
  window_end: string;
  request_ids: string[];
  trace_ids: string[];
  alerts: Pick<Alert, 'id' | 'source' | 'summary' | 'service_name' | 'severity' | 'status' | 'occurrence_count' | 'request_id' | 'trace_id' | 'evidence_url' | 'first_received_at' | 'last_received_at'>[];
  links: IncidentEvidenceLinks;
}
