import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { environment } from '../../../environments/environment';
import { Dashboard } from './dashboard';

describe('Dashboard', () => {
  let http: HttpTestingController;
  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [Dashboard],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
  });
  afterEach(() => {
    http.verify();
    vi.useRealTimers();
  });

  function flushInitialRequests(): void {
    http
      .expectOne(`${environment.apiBaseUrl}/health`)
      .flush({ application_name: 'API', status: 'ok', api_version: 'v1' });
    http.expectOne(`${environment.apiBaseUrl}/incidents/summary`).flush({
      active_count: 0,
      acknowledged_active_count: 0,
      unacknowledged_active_count: 0,
      critical_count: 0,
      resolved_count: 0,
      active_incidents: [],
      recent_incidents: [],
    });
  }

  it('shows checking then connected while preserving clearly labeled placeholders', () => {
    const fixture = TestBed.createComponent(Dashboard);
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Checking');
    flushInitialRequests();
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Connected');
    expect(fixture.nativeElement.textContent).toContain('API v1');
    expect(fixture.nativeElement.textContent).toContain('No active incidents');
    expect(fixture.nativeElement.textContent).toContain('No recent incidents');
  });

  it('shows unavailable on network errors and supports retry', () => {
    const fixture = TestBed.createComponent(Dashboard);
    fixture.detectChanges();
    http.expectOne(`${environment.apiBaseUrl}/health`).error(new ProgressEvent('error'));
    http.expectOne(`${environment.apiBaseUrl}/incidents/summary`).error(new ProgressEvent('error'));
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Unavailable');
    (fixture.nativeElement.querySelector('button') as HTMLButtonElement).click();
    flushInitialRequests();
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Connected');
  });

  it('refreshes only when enabled and cancels polling when disabled', () => {
    vi.useFakeTimers();
    const fixture = TestBed.createComponent(Dashboard);
    fixture.detectChanges();
    const health = { application_name: 'API', status: 'ok', api_version: 'v1' };
    flushInitialRequests();
    fixture.componentInstance.autoRefresh.setValue(true);
    vi.advanceTimersByTime(60000);
    http.expectOne(`${environment.apiBaseUrl}/health`).flush(health);
    http.expectOne(`${environment.apiBaseUrl}/incidents/summary`).flush({
      active_count: 0,
      acknowledged_active_count: 0,
      unacknowledged_active_count: 0,
      critical_count: 0,
      resolved_count: 0,
      active_incidents: [],
      recent_incidents: [],
    });
    fixture.componentInstance.autoRefresh.setValue(false);
    vi.advanceTimersByTime(60000);
    http.expectNone(`${environment.apiBaseUrl}/health`);
    fixture.destroy();
  });

  it('cancels an in-flight request when destroyed', () => {
    const fixture = TestBed.createComponent(Dashboard);
    fixture.detectChanges();
    const request = http.expectOne(`${environment.apiBaseUrl}/health`);
    const summary = http.expectOne(`${environment.apiBaseUrl}/incidents/summary`);
    fixture.destroy();
    expect(request.cancelled).toBe(true);
    expect(summary.cancelled).toBe(true);
  });
});
