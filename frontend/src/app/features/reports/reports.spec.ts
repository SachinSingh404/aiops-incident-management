import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter, Router } from '@angular/router';
import { vi } from 'vitest';
import { environment } from '../../../environments/environment';
import { Reports } from './reports';

describe('Reports', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [Reports],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
  });

  afterEach(() => http.verify());

  it('loads saved reports and generates one from an incident ID', () => {
    const fixture = TestBed.createComponent(Reports);
    fixture.detectChanges();
    http.expectOne((request) => request.url === `${environment.apiBaseUrl}/reports`).flush({
      items: [{ id: 3, incident_id: 2, title: 'Incident #2: Checkout errors', summary: 'Open high incident.', created_at: '2026-12-11T09:00:00Z' }],
      total: 1, page: 1, page_size: 20,
    });
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Checkout errors');

    fixture.componentInstance.incidentId.setValue('2');
    fixture.componentInstance.generate();
    const generate = http.expectOne(`${environment.apiBaseUrl}/reports/incidents/2`);
    expect(generate.request.method).toBe('POST');
    expect(generate.request.body).toEqual({});
    generate.flush({
      id: 4, incident_id: 2, title: 'Incident #2: Checkout errors', summary: 'Open high incident.', created_at: '2026-12-11T09:01:00Z', markdown: '# Report', snapshot: {},
    });
  });
});
