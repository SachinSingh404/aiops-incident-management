import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { environment } from '../../../environments/environment';
import { Incidents } from './incidents';

const incident = {
  id: 1,
  title: 'Database connection failure',
  description: 'The application cannot reach its database.',
  status: 'open',
  severity: 'high',
  source: 'manual',
  assignee: null,
  acknowledged_at: null,
  resolved_at: null,
  resolved_by: null,
  resolution_note: null,
  created_at: '2026-12-09T07:00:00Z',
  updated_at: '2026-12-09T07:00:00Z',
} as const;

const page = { items: [incident], total: 1, page: 1, page_size: 20 };

describe('Incidents', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [Incidents],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('loads incidents and submits a manual incident', () => {
    const fixture = TestBed.createComponent(Incidents);
    fixture.detectChanges();
    http.expectOne((request) => request.url === `${environment.apiBaseUrl}/incidents/page`).flush(page);
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Database connection failure');

    fixture.componentInstance.createForm.setValue({
      title: 'Manual validation',
      description: '',
      source: 'manual',
      severity: 'medium',
    });
    fixture.componentInstance.createIncident();
    const create = http.expectOne(`${environment.apiBaseUrl}/incidents`);
    expect(create.request.method).toBe('POST');
    expect(create.request.body).toEqual({
      title: 'Manual validation',
      description: null,
      source: 'manual',
      severity: 'medium',
    });
    create.flush({ ...incident, id: 2, title: 'Manual validation', severity: 'medium' });
    http.expectOne((request) => request.url === `${environment.apiBaseUrl}/incidents/page`).flush(page);
  });

  it('sends server-side filters to the paginated incident endpoint', () => {
    const fixture = TestBed.createComponent(Incidents);
    fixture.detectChanges();
    http.expectOne((request) => request.url === `${environment.apiBaseUrl}/incidents/page`).flush(page);

    fixture.componentInstance.filters.patchValue({ search: 'database', acknowledged: 'false' });
    fixture.componentInstance.applyFilters();
    const filtered = http.expectOne((request) => request.url === `${environment.apiBaseUrl}/incidents/page`);
    expect(filtered.request.params.get('search')).toBe('database');
    expect(filtered.request.params.get('acknowledged')).toBe('false');
    expect(filtered.request.params.get('page')).toBe('1');
    filtered.flush(page);
  });
});
