import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { environment } from '../../../environments/environment';
import { Alerts } from './alerts';

describe('Alerts', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ imports: [Alerts], providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])] });
    http = TestBed.inject(HttpTestingController);
  });
  afterEach(() => http.verify());

  it('loads normalized alerts', () => {
    const fixture = TestBed.createComponent(Alerts);
    fixture.detectChanges();
    http.expectOne((request) => request.url === `${environment.apiBaseUrl}/alerts/page`).flush({ items: [{
      id: 1, fingerprint: 'a'.repeat(64), source: 'prometheus', summary: 'High error rate', description: null,
      service_name: 'sample-monitored-app', severity: 'high', status: 'active', occurrence_count: 2, incident_id: 3,
      request_id: null, trace_id: null, evidence_url: null, first_received_at: '2026-12-09T07:00:00Z', last_received_at: '2026-12-09T07:01:00Z', created_at: '2026-12-09T07:00:00Z', updated_at: '2026-12-09T07:01:00Z',
    }], total: 1, page: 1, page_size: 20 });
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('High error rate');
    expect(fixture.nativeElement.textContent).toContain('2×');
  });
});
