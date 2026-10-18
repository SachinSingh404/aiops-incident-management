import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ActivatedRoute, provideRouter } from '@angular/router';
import { convertToParamMap } from '@angular/router';
import { environment } from '../../../environments/environment';
import { IncidentDetail } from './incident-detail';

const incident = {
  id: 1, title: 'Database connection failure', description: null, status: 'open', severity: 'high', source: 'manual',
  assignee: null, acknowledged_at: null,
  resolved_at: null, resolved_by: null, resolution_note: null,
  created_at: '2026-12-09T07:00:00Z', updated_at: '2026-12-09T07:00:00Z',
} as const;

const evidence = {
  incident_id: 1,
  service_name: 'sample-monitored-app',
  window_start: incident.created_at,
  window_end: incident.updated_at,
  request_ids: [],
  trace_ids: [],
  alerts: [],
  links: {
    service_dashboard_url: 'http://localhost:3000/d/aiops-services/aiops-service-overview',
    loki_url: 'http://localhost:3000/explore?logs',
    metrics_url: 'http://localhost:3000/explore?metrics',
    traces: [],
  },
};

describe('IncidentDetail', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [IncidentDetail],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: ActivatedRoute, useValue: { snapshot: { paramMap: convertToParamMap({ id: '1' }) } } },
      ],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('loads incident details and adds an investigation note', () => {
    const fixture = TestBed.createComponent(IncidentDetail);
    fixture.detectChanges();
    http.expectOne(`${environment.apiBaseUrl}/incidents/1`).flush(incident);
    http.expectOne(`${environment.apiBaseUrl}/incidents/1/events`).flush([]);
    http.expectOne(`${environment.apiBaseUrl}/alerts?incident_id=1`).flush([]);
    http.expectOne(`${environment.apiBaseUrl}/incidents/1/evidence`).flush(evidence);
    http.expectOne(`${environment.apiBaseUrl}/incidents/1/investigations`).flush([]);
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Database connection failure');

    fixture.componentInstance.noteForm.setValue({ message: 'Checking logs', requestId: '', traceId: '' });
    fixture.componentInstance.addNote();
    const note = http.expectOne(`${environment.apiBaseUrl}/incidents/1/events`);
    expect(note.request.method).toBe('POST');
    expect(note.request.body).toEqual({ message: 'Checking logs', request_id: null, trace_id: null });
    note.flush({ id: 1, incident_id: 1, event_type: 'note', message: 'Checking logs', previous_value: null, new_value: null, request_id: null, trace_id: null, created_at: incident.created_at });
    http.expectOne(`${environment.apiBaseUrl}/incidents/1`).flush(incident);
    http.expectOne(`${environment.apiBaseUrl}/incidents/1/events`).flush([]);
    http.expectOne(`${environment.apiBaseUrl}/alerts?incident_id=1`).flush([]);
    http.expectOne(`${environment.apiBaseUrl}/incidents/1/evidence`).flush(evidence);
    http.expectOne(`${environment.apiBaseUrl}/incidents/1/investigations`).flush([]);
  });
});
