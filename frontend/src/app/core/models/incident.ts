export type IncidentStatus = 'open' | 'investigating' | 'resolved' | 'closed';
export type IncidentSeverity = 'low' | 'medium' | 'high' | 'critical';

export interface Incident {
  id: number;
  title: string;
  description: string | null;
  status: IncidentStatus;
  severity: IncidentSeverity;
  source: string;
  assignee: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
  resolved_by: string | null;
  resolution_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface IncidentDashboard {
  active_count: number;
  acknowledged_active_count: number;
  unacknowledged_active_count: number;
  critical_count: number;
  resolved_count: number;
  active_incidents: Incident[];
  recent_incidents: Incident[];
}

export interface IncidentPage {
  items: Incident[];
  total: number;
  page: number;
  page_size: number;
}

export interface IncidentCreate {
  title: string;
  description?: string | null;
  source: string;
  severity: IncidentSeverity;
}

export interface IncidentUpdate {
  status?: IncidentStatus;
  severity?: IncidentSeverity;
}

export interface IncidentAcknowledge {
  assignee: string;
}

export interface IncidentResolve {
  resolved_by: string;
  resolution_note: string;
}

export interface IncidentReopen {
  reason: string;
}

export interface IncidentEvent {
  id: number;
  incident_id: number;
  event_type: string;
  message: string | null;
  previous_value: string | null;
  new_value: string | null;
  request_id: string | null;
  trace_id: string | null;
  created_at: string;
}

export interface IncidentEventCreate {
  message: string;
  request_id?: string | null;
  trace_id?: string | null;
}
