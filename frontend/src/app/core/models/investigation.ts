export interface InvestigationSource {
  title: string;
  path: string;
  score: number;
  excerpt: string;
}

export interface InvestigationFinding {
  kind: string;
  text: string;
}

export interface Investigation {
  id: number;
  incident_id: number;
  mode: string;
  summary: string;
  findings: InvestigationFinding[];
  sources: InvestigationSource[];
  ai_status: string;
  ai_analysis: string | null;
  created_at: string;
}
