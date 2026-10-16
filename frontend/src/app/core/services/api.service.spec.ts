import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { environment } from '../../../environments/environment';
import { ApiService } from './api.service';

describe('ApiService', () => {
  let http: HttpTestingController;
  let service: ApiService;
  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpTestingController);
    service = TestBed.inject(ApiService);
  });
  afterEach(() => {
    http.verify();
    vi.useRealTimers();
  });

  it('requests the configured health endpoint', () => {
    const received = vi.fn();
    service.getHealth().subscribe(received);
    const request = http.expectOne(`${environment.apiBaseUrl}/health`);
    expect(request.request.method).toBe('GET');
    const health = { application_name: 'Test API', status: 'ok', api_version: 'v1' };
    request.flush(health);
    expect(received).toHaveBeenCalledWith(health);
  });

  it('propagates HTTP failures', () => {
    const error = vi.fn();
    service.getHealth().subscribe({ error });
    http
      .expectOne(`${environment.apiBaseUrl}/health`)
      .flush({}, { status: 503, statusText: 'Unavailable' });
    expect(error).toHaveBeenCalled();
  });

  it('rejects malformed health responses', () => {
    const error = vi.fn();
    service.getHealth().subscribe({ error });
    http.expectOne(`${environment.apiBaseUrl}/health`).flush({ status: 'unknown' });
    expect(error).toHaveBeenCalled();
  });

  it('times out stalled requests after five seconds', () => {
    vi.useFakeTimers();
    const error = vi.fn();
    service.getHealth().subscribe({ error });
    const request = http.expectOne(`${environment.apiBaseUrl}/health`);
    vi.advanceTimersByTime(5000);
    expect(error).toHaveBeenCalled();
    expect(request.cancelled).toBe(true);
  });
});
