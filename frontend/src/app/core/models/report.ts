export interface IncidentReport {
  id: number;
  incident_id: number;
  title: string;
  summary: string;
  created_at: string;
}

export interface IncidentReportDetail extends IncidentReport {
  markdown: string;
  snapshot: Record<string, unknown>;
}

export interface IncidentReportPage {
  items: IncidentReport[];
  total: number;
  page: number;
  page_size: number;
}
