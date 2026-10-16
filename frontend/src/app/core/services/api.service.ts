import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { map, Observable, timeout } from 'rxjs';
import { environment } from '../../../environments/environment';
import { HealthResponse } from '../models/health';
import { Incident, IncidentAcknowledge, IncidentCreate, IncidentDashboard, IncidentEvent, IncidentEventCreate, IncidentPage, IncidentReopen, IncidentResolve, IncidentSeverity, IncidentStatus, IncidentUpdate } from '../models/incident';
import { Alert, AlertPage, AlertStatus } from '../models/alert';
import { IncidentEvidence } from '../models/incident-evidence';
import { IncidentReportDetail, IncidentReportPage } from '../models/report';
import { Investigation } from '../models/investigation';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl.replace(/\/$/, '');

  getHealth(): Observable<HealthResponse> {
    return this.http.get<HealthResponse>(`${this.baseUrl}/health`).pipe(
      timeout(5000),
      map((response) => {
        if (
          response?.status !== 'ok' ||
          typeof response.application_name !== 'string' ||
          typeof response.api_version !== 'string'
        ) {
          throw new Error('Unexpected health response');
        }
        return response;
      }),
    );
  }

  getIncidentDashboard(): Observable<IncidentDashboard> {
    return this.http.get<IncidentDashboard>(`${this.baseUrl}/incidents/summary`).pipe(timeout(5000));
  }

  getIncidents(filters?: { status?: IncidentStatus; severity?: IncidentSeverity }): Observable<Incident[]> {
    const params: Record<string, string> = {};
    if (filters?.status) params['status'] = filters.status;
    if (filters?.severity) params['severity'] = filters.severity;
    return this.http
      .get<Incident[]>(`${this.baseUrl}/incidents`, { params })
      .pipe(timeout(5000));
  }

  getIncidentPage(filters: { page: number; pageSize: number; status?: IncidentStatus; severity?: IncidentSeverity; source?: string; assignee?: string; acknowledged?: boolean; search?: string; sort: 'created_at' | 'updated_at'; direction: 'asc' | 'desc' }): Observable<IncidentPage> {
    const params: Record<string, string> = { page: String(filters.page), page_size: String(filters.pageSize), sort: filters.sort, direction: filters.direction };
    if (filters.status) params['status'] = filters.status;
    if (filters.severity) params['severity'] = filters.severity;
    if (filters.source) params['source'] = filters.source;
    if (filters.assignee) params['assignee'] = filters.assignee;
    if (filters.acknowledged !== undefined) params['acknowledged'] = String(filters.acknowledged);
    if (filters.search) params['search'] = filters.search;
    return this.http.get<IncidentPage>(`${this.baseUrl}/incidents/page`, { params }).pipe(timeout(5000));
  }

  createIncident(incident: IncidentCreate): Observable<Incident> {
    return this.http.post<Incident>(`${this.baseUrl}/incidents`, incident).pipe(timeout(5000));
  }

  updateIncident(id: number, update: IncidentUpdate): Observable<Incident> {
    return this.http.patch<Incident>(`${this.baseUrl}/incidents/${id}`, update).pipe(timeout(5000));
  }

  acknowledgeIncident(id: number, acknowledgement: IncidentAcknowledge): Observable<Incident> {
    return this.http.post<Incident>(`${this.baseUrl}/incidents/${id}/acknowledge`, acknowledgement).pipe(timeout(5000));
  }

  resolveIncident(id: number, resolution: IncidentResolve): Observable<Incident> {
    return this.http.post<Incident>(`${this.baseUrl}/incidents/${id}/resolve`, resolution).pipe(timeout(5000));
  }

  reopenIncident(id: number, reopening: IncidentReopen): Observable<Incident> {
    return this.http.post<Incident>(`${this.baseUrl}/incidents/${id}/reopen`, reopening).pipe(timeout(5000));
  }

  getIncident(id: number): Observable<Incident> {
    return this.http.get<Incident>(`${this.baseUrl}/incidents/${id}`).pipe(timeout(5000));
  }

  getIncidentEvents(id: number): Observable<IncidentEvent[]> {
    return this.http.get<IncidentEvent[]>(`${this.baseUrl}/incidents/${id}/events`).pipe(timeout(5000));
  }

  getIncidentEvidence(id: number): Observable<IncidentEvidence> {
    return this.http.get<IncidentEvidence>(`${this.baseUrl}/incidents/${id}/evidence`).pipe(timeout(5000));
  }

  createIncidentEvent(id: number, event: IncidentEventCreate): Observable<IncidentEvent> {
    return this.http.post<IncidentEvent>(`${this.baseUrl}/incidents/${id}/events`, event).pipe(timeout(5000));
  }

  getAlerts(status?: AlertStatus, incidentId?: number): Observable<Alert[]> {
    const params: Record<string, string> = {};
    if (status) params['status'] = status;
    if (incidentId) params['incident_id'] = String(incidentId);
    return this.http.get<Alert[]>(`${this.baseUrl}/alerts`, { params }).pipe(timeout(5000));
  }

  getAlertPage(filters: { page: number; pageSize: number; status?: AlertStatus; source?: string; serviceName?: string; search?: string; sort: 'last_received_at' | 'first_received_at'; direction: 'asc' | 'desc' }): Observable<AlertPage> {
    const params: Record<string, string> = { page: String(filters.page), page_size: String(filters.pageSize), sort: filters.sort, direction: filters.direction };
    if (filters.status) params['status'] = filters.status;
    if (filters.source) params['source'] = filters.source;
    if (filters.serviceName) params['service_name'] = filters.serviceName;
    if (filters.search) params['search'] = filters.search;
    return this.http.get<AlertPage>(`${this.baseUrl}/alerts/page`, { params }).pipe(timeout(5000));
  }

  getAlert(id: number): Observable<Alert> {
    return this.http.get<Alert>(`${this.baseUrl}/alerts/${id}`).pipe(timeout(5000));
  }

  getReportPage(filters: { page: number; pageSize: number; incidentId?: number }): Observable<IncidentReportPage> {
    const params: Record<string, string> = { page: String(filters.page), page_size: String(filters.pageSize) };
    if (filters.incidentId) params['incident_id'] = String(filters.incidentId);
    return this.http.get<IncidentReportPage>(`${this.baseUrl}/reports`, { params }).pipe(timeout(5000));
  }

  generateIncidentReport(incidentId: number): Observable<IncidentReportDetail> {
    return this.http.post<IncidentReportDetail>(`${this.baseUrl}/reports/incidents/${incidentId}`, {}).pipe(timeout(10000));
  }

  getReport(reportId: number): Observable<IncidentReportDetail> {
    return this.http.get<IncidentReportDetail>(`${this.baseUrl}/reports/${reportId}`).pipe(timeout(5000));
  }

  getReportExportUrl(reportId: number, format: 'markdown' | 'json'): string {
    return `${this.baseUrl}/reports/${reportId}/export?format=${format}`;
  }

  getInvestigations(incidentId: number): Observable<Investigation[]> {
    return this.http.get<Investigation[]>(`${this.baseUrl}/incidents/${incidentId}/investigations`).pipe(timeout(5000));
  }

  createInvestigation(incidentId: number): Observable<Investigation> {
    return this.http.post<Investigation>(`${this.baseUrl}/incidents/${incidentId}/investigations`, {}).pipe(timeout(10000));
  }

  createAiAnalysis(incidentId: number, investigationId: number): Observable<Investigation> {
    return this.http.post<Investigation>(`${this.baseUrl}/incidents/${incidentId}/investigations/${investigationId}/ai-analysis`, {}).pipe(timeout(40000));
  }
}
